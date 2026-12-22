using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using Autodesk.AutoCAD.ApplicationServices.Core;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Geometry;
using Autodesk.AutoCAD.Runtime;

[assembly: CommandClass(typeof(Axis.Host.Commands))]
[assembly: ExtensionApplication(typeof(Axis.Host.Review))]
namespace Axis.Host
{
    public sealed class Commands
    {
        static readonly string Bin = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        static readonly string Root = Path.GetFullPath(Path.Combine(Bin, @"..\.."));
        static string Latest => Path.Combine(Root, "out", "latest.dxf");

        [CommandMethod("AXISOPEN", CommandFlags.Session)]
        public void OpenDesk()
        {
            Process.Start(new ProcessStartInfo(Path.Combine(Bin, "Axis.Start.exe")) { WorkingDirectory = Root });
        }

        [CommandMethod("AXISFOCUS", CommandFlags.Modal | CommandFlags.NoUndoMarker)]
        public void FocusSheet() => Review.Open();

        [CommandMethod("AXISIN", CommandFlags.Modal)]
        public void Import()
        {
            var doc = Application.DocumentManager.MdiActiveDocument;
            var db = doc.Database;
            var ed = doc.Editor;
            if (!File.Exists(Latest)) { ed.WriteMessage("\nAXIS: 请用 AXISOPEN 打开工作台，先导出一套图纸。"); return; }
            if (db.Insunits != UnitsValue.Millimeters && db.Insunits != UnitsValue.Undefined)
            { ed.WriteMessage("\nAXIS: 请打开以毫米为单位的图纸后再导入。"); return; }
            if (!db.TileMode) { ed.WriteMessage("\nAXIS: 请先切换到模型空间。"); return; }
            try
            {
                bool blank;
                int count=0;
                var dimensions=new List<ObjectId>();
                var frame=new Extents3d();
                bool hasFrame=false;
                using (var source = ReadSource())
                using (var tx = db.TransactionManager.StartTransaction())
                {
                    var target = (BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db), OpenMode.ForRead);
                    blank=!target.Cast<ObjectId>().Any();
                    var basePoint = Point3d.Origin;
                    if (!blank)
                    {
                        var point = ed.GetPoint("\n指定图纸左下角位置，Esc 取消: ");
                        if (point.Status != PromptStatus.OK) return;
                        basePoint = point.Value.TransformBy(ed.CurrentUserCoordinateSystem);
                    }
                    ObjectId[] src;
                    using (var from = source.TransactionManager.StartOpenCloseTransaction())
                    {
                        var model = (BlockTableRecord)from.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(source), OpenMode.ForRead);
                        src=model.Cast<ObjectId>().ToArray();
                        from.Commit();
                    }
                    using (var ids = new ObjectIdCollection(src))
                    using (var map = new IdMapping())
                    {
                        source.WblockCloneObjects(ids, target.ObjectId, map, DuplicateRecordCloning.Ignore, false);
                        foreach (ObjectId id in ids)
                        {
                            var pair=map[id];
                            if (!pair.IsCloned) continue;
                            var entity=(Entity)tx.GetObject(pair.Value,basePoint==Point3d.Origin ? OpenMode.ForRead : OpenMode.ForWrite);
                            if (basePoint != Point3d.Origin) entity.TransformBy(Matrix3d.Displacement(basePoint-Point3d.Origin));
                            count++;
                            if (entity is Dimension) dimensions.Add(pair.Value);
                            if (blank && entity is Curve && entity.Layer=="AX_FRAME")
                            {
                                frame.AddExtents(entity.GeometricExtents);
                                hasFrame=true;
                            }
                        }
                        if (count != ids.Count) throw new InvalidOperationException("对象数量不一致，已放弃导入。");
                    }
                    // A DXF side database can supply definitions without live *D graphics.
                    // Rebuild after ID translation and displacement, in the active database.
                    foreach (var id in dimensions)
                    {
                        var dim=(Dimension)tx.GetObject(id,OpenMode.ForWrite);
                        if (dim is DiametricDimension)
                        {
                            // AutoCAD includes the diameter sign in the measured value.
                            // Accept older AXIS DXFs that also carried an explicit sign.
                            dim.DimensionText=dim.DimensionText.Replace("%%c<>","<>").Replace("%%C<>","<>").Replace("Ø<>","<>");
                            dim.Dimtad=0;
                            dim.Dimtofl=false;
                        }
                        dim.RecomputeDimensionBlock(true);
                        dim.RecordGraphicsModified(true);
                        if (!HasGraphics(tx,dim))
                            throw new InvalidDataException("标注未生成尺寸线或文字，导入已回滚。");
                    }
                    using(var audit=source.TransactionManager.StartTransaction())
                    {
                        var from=(DBDictionary)audit.GetObject(source.NamedObjectsDictionaryId,OpenMode.ForRead);
                        var entry=(Xrecord)audit.GetObject(from.GetAt("AXIS_REVIEW"),OpenMode.ForRead);
                        var to=(DBDictionary)tx.GetObject(db.NamedObjectsDictionaryId,OpenMode.ForWrite);
                        var copy=new Xrecord {Data=entry.Data};
                        to.SetAt(to.Contains("AXIS_REVIEW")?"AXIS_REVIEW_"+Guid.NewGuid().ToString("N"):"AXIS_REVIEW",copy);
                        tx.AddNewlyCreatedDBObject(copy,true);
                    }
                    tx.Commit();
                }
                ed.WriteMessage($"\nAXIS_IMPORTED entities={count} dimensions={dimensions.Count} mm");
                if (blank && hasFrame)
                {
                    FitSheet(ed,frame);
                    Application.SetSystemVariable("GRIDMODE",(short)0);
                }
                ed.Regen();
                using (var verify=db.TransactionManager.StartOpenCloseTransaction())
                {
                    int shown=dimensions.Count(id=>HasGraphics(verify,(Dimension)verify.GetObject(id,OpenMode.ForRead)));
                    ed.WriteMessage($"\nAXIS_GRAPHICS ready={shown}/{dimensions.Count}\n");
                    if (shown!=dimensions.Count) throw new InvalidDataException("提交后标注图形异常，请检查当前图。");
                }
                ed.UpdateScreen();
            }
            catch (System.Exception e) { ed.WriteMessage("\nAXIS_ERROR " + e.Message); }
        }

        static bool HasGraphics(Transaction tx, Dimension dim)
        {
            var id=dim.DimBlockId;
            if (!dim.Visible || id.IsNull || !id.IsValid || id.IsErased) return false;
            var layer=(LayerTableRecord)tx.GetObject(dim.LayerId,OpenMode.ForRead);
            if (layer.IsOff || layer.IsFrozen) return false;
            var block=(BlockTableRecord)tx.GetObject(id,OpenMode.ForRead);
            bool text=false, line=false;
            foreach (ObjectId child in block)
            {
                var item=(Entity)tx.GetObject(child,OpenMode.ForRead);
                if (!item.Visible) continue;
                text |= item is MText mt && !string.IsNullOrWhiteSpace(mt.Contents) ||
                        item is DBText dt && !string.IsNullOrWhiteSpace(dt.TextString);
                line |= item is Line l && l.Length>1e-8 || item is Polyline p && p.Length>1e-8;
                if (text && line) return true;
            }
            return false;
        }

        static void FitSheet(Editor ed,Extents3d bounds)
        {
            // Reserve space under the sheet for a floating command history. Never
            // execute nested zoom commands while the clone transaction is active.
            using (var view=ed.GetCurrentView())
            {
                if (view.Height<=0 || view.Width<=0) return;
                var aspect=view.Width/view.Height;
                var size=bounds.MaxPoint-bounds.MinPoint;
                if (size.X<=0 || size.Y<=0) return;
                var center=bounds.MinPoint+size*.5;
                double height=Math.Max(size.Y/.68,size.X*1.07/aspect);
                view.ViewDirection=Vector3d.ZAxis;
                view.ViewTwist=0;
                view.Target=Point3d.Origin;
                view.CenterPoint=new Point2d(center.X,center.Y-.137*height);
                view.Height=height;
                view.Width=height*aspect;
                ed.SetCurrentView(view);
            }
        }

        [CommandMethod("AXISDWG", CommandFlags.Modal)]
        public void WriteDrawing()
        {
            var editor=Application.DocumentManager.MdiActiveDocument.Editor;
            try
            {
                var file=new FileInfo(Latest);
                if (!file.Exists) throw new FileNotFoundException("请先从工作台导出。");
                var expected=File.ReadAllBytes(file.FullName);
                var origin=file.Directory.EnumerateDirectories().Where(d=>!d.Name.StartsWith("."))
                    .Select(d=>new FileInfo(Path.Combine(d.FullName,"sheet.dxf")))
                    .Where(f=>f.Exists && f.Length==file.Length)
                    .OrderByDescending(f=>f.LastWriteTimeUtc)
                    .FirstOrDefault(f=>File.ReadAllBytes(f.FullName).SequenceEqual(expected));
                if (origin==null) throw new FileNotFoundException("无法定位对应的导出目录，请重新导出。");
                var dest=Path.ChangeExtension(origin.FullName,".dwg");
                if (File.Exists(dest))
                    dest=Path.Combine(origin.DirectoryName,"sheet_"+DateTime.Now.ToString("HHmmssfff")+".dwg");
                if (File.Exists(dest)) throw new IOException("目标图纸已存在。");
                using (var source=ReadSource(origin.FullName))
                {
                    source.SaveAs(dest,DwgVersion.AC1032);
                }
                using (var check=new Database(false,true))
                {
                    check.ReadDwgFile(dest,FileOpenMode.OpenForReadAndAllShare,true,null);
                    using (var tr=check.TransactionManager.StartTransaction())
                    {
                        var model=(BlockTableRecord)tr.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(check),OpenMode.ForRead);
                        int count=model.Cast<ObjectId>().Count(id=>tr.GetObject(id,OpenMode.ForRead) is Dimension);
                        if (check.Insunits!=UnitsValue.Millimeters) throw new InvalidDataException("DWG 单位异常。");
                        editor.WriteMessage($"\nAXIS_DWG_REOPENED dimensions={count} mm file={dest}");
                        tr.Commit();
                    }
                }
            }
            catch (System.Exception e) { editor.WriteMessage("\nAXIS_ERROR " + e.Message); }
        }

        static string Approval(string path)
        {
            using (var stream=File.OpenRead(path))
            using (var hasher=System.Security.Cryptography.SHA256.Create())
            {
                string sha=BitConverter.ToString(hasher.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
                var receipt=Path.Combine(Path.GetDirectoryName(path),"approved",sha+".ok");
                if(!File.Exists(receipt)) throw new InvalidDataException("工程检查未通过或文件已变更，请从工作台重新复核导出。");
                var line=File.ReadAllText(receipt);
                if(!line.StartsWith("AXIS-REVIEW-1 "+sha+" ",StringComparison.Ordinal))
                    throw new InvalidDataException("工程检查记录与图纸不匹配。");
                return line;
            }
        }

        static Database ReadSource(string path=null)
        {
            var source = new Database(false,true);
            try
            {
                string file=path ?? Latest;
                using(var guard=File.Open(file,FileMode.Open,FileAccess.Read,FileShare.Read))
                {
                    var receipt=Approval(file);
                    source.DxfIn(file,null);
                    using(var tr=source.TransactionManager.StartTransaction())
                    {
                        var dict=(DBDictionary)tr.GetObject(source.NamedObjectsDictionaryId,OpenMode.ForWrite);
                        var record=new Xrecord();
                        dict.SetAt("AXIS_REVIEW",record);
                        tr.AddNewlyCreatedDBObject(record,true);
                        record.Data=new ResultBuffer(new TypedValue((int)DxfCode.Text,receipt));
                        tr.Commit();
                    }
                }
                return source;
            }
            catch { source.Dispose(); throw; }
        }

        static TypedValue[] Metadata(Dimension dim)
        {
            using (var data = dim.GetXDataForApplication("AXIS"))
                return data?.AsArray() ?? Array.Empty<TypedValue>();
        }

        static double Nominal(Dimension d)
        {
            double value=d.Measurement;
            if (d is Point3AngularDimension || d is LineAngularDimension2) value*=180.0/Math.PI;
            return d is OrdinateDimension ? Math.Abs(value) : value;
        }

        [CommandMethod("AXISTABLE")]
        public void BuildTables()
        {
            var doc=Application.DocumentManager.MdiActiveDocument;
            var db=doc.Database;
            using(var tx=db.TransactionManager.StartTransaction())
            {
                var model=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db),OpenMode.ForWrite);
                var data=new List<(DBText text, int page, int row, int col, double scale)>();
                foreach(ObjectId id in model)
                {
                    if (!(tx.GetObject(id,OpenMode.ForRead) is DBText cell) || !cell.Layer.StartsWith("AX_")) continue;
                    using(var info=cell.GetXDataForApplication("AXIS_CELL"))
                    {
                        var parts=info?.AsArray();
                        if(parts==null || parts.Length!=5) continue;
                        data.Add((cell,Convert.ToInt32(parts[1].Value),Convert.ToInt32(parts[2].Value),
                                  Convert.ToInt32(parts[3].Value),Convert.ToDouble(parts[4].Value)));
                    }
                }
                int tables=0,rows=0;
                foreach(var cells in data.GroupBy(c=>c.page))
                {
                    int count=cells.Max(c=>c.row)+1;
                    if(count<2 || count>29 || cells.Count()!=count*9 || cells.Select(c=>(c.row,c.col)).Distinct().Count()!=count*9 ||
                       cells.Any(c=>c.row<0 || c.col<0 || c.col>8 || c.scale<=0)) continue;
                    var head=cells.Single(c=>c.row==0 && c.col==0);
                    double s=head.scale;
                    double pitch=head.text.AlignmentPoint.Y-cells.Single(c=>c.row==1 && c.col==0).text.AlignmentPoint.Y;
                    if(pitch<7*s || pitch>9.1*s) continue;
                    var table=new Table { TableStyle=db.Tablestyle,Layer="AX_DIM" };
                    table.SetSize(count,9);
                    table.UnmergeCells(CellRange.Create(table,0,0,0,8));
                    table.Position=head.text.AlignmentPoint+new Vector3d(-5*s,pitch/2,0);
                    table.SetRowHeight(pitch);
                    table.SetColumnWidth(42*s);
                    foreach(var src in cells)
                    {
                        var dest=table.Cells[src.row,src.col];
                        dest.Alignment=CellAlignment.MiddleCenter;
                        dest.TextHeight=2.65*s;
                        dest.TextString=src.text.TextString;
                    }
                    table.GenerateLayout();
                    model.AppendEntity(table);
                    tx.AddNewlyCreatedDBObject(table,true);
                    var walls=new List<TypedValue>{new TypedValue(1001,"AXIS_HOLE")};
                    foreach(var src in cells.Where(c=>c.col==1 && c.row>0).OrderBy(c=>c.row))
                    using(var item=src.text.GetXDataForApplication("AXIS_HOLE"))
                    {
                        if(item==null) continue; // Issued drawings prior to the B-Rep manifest.
                        var info=item.AsArray();
                        if(info.Length<8 || Convert.ToInt32(info[1].Value)!=src.row ||
                           info[2].Value.ToString()!=src.text.TextString)
                            throw new InvalidDataException("孔表行号或来源特征不一致，已取消转换。");
                        walls.AddRange(info.Skip(1));
                    }
                    if(walls.Count>1)
                        using(var evidence=new ResultBuffer(walls.ToArray())) table.XData=evidence;
                    foreach(var src in cells)
                    {
                        if(table.Cells[src.row,src.col].TextString!=src.text.TextString)
                            throw new InvalidDataException("孔表内容不一致，取消转换。");
                        src.text.UpgradeOpen();
                        src.text.Erase();
                    }
                    rows+=count-1;
                    tables++;
                }
                tx.Commit();
                doc.Editor.WriteMessage($"\nAXIS_TABLE tables={tables} rows={rows}\n");
            }
        }

        [CommandMethod("AXISPAGE")]
        public void ZoomPage()
        {
            var doc=Application.DocumentManager.MdiActiveDocument;
            var db=doc.Database;
            using(var tx=db.TransactionManager.StartOpenCloseTransaction())
            {
                var space=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db),OpenMode.ForRead);
                var frames=space.Cast<ObjectId>().Select(id=>tx.GetObject(id,OpenMode.ForRead)).OfType<Polyline>()
                    .Where(p=>p.Layer=="AX_FRAME" && p.NumberOfVertices>=5).Select(p=>p.GeometricExtents)
                    .OrderBy(ex=>ex.MinPoint.X).ToList();
                if(frames.Count==0) {doc.Editor.WriteMessage("\n未找到图框。");return;}
                var opt=new PromptIntegerOptions($"\n图纸页码 1-{frames.Count} <1>: ")
                    {AllowNone=true,LowerLimit=1,UpperLimit=frames.Count,DefaultValue=1,UseDefaultValue=true};
                var pick=doc.Editor.GetInteger(opt);
                if(pick.Status!=PromptStatus.OK && pick.Status!=PromptStatus.None) return;
                FitSheet(doc.Editor,frames[pick.Status==PromptStatus.None?0:pick.Value-1]);
                doc.Editor.UpdateScreen();
            }
        }

        // AXIS carries the legacy dimension link. AXIS_BREP adds every
        // contributing face, the associated axes and end faces in chunks.
        public static string GeometryEvidence(Entity entity)
        {
            using(var rb=entity.GetXDataForApplication("AXIS_BREP"))
                return rb==null ? "" : string.Concat(rb.AsArray().Skip(1).Select(t=>t.Value.ToString()));
        }

        static string EvidenceTitle(Entity entity)
        {
            var text=GeometryEvidence(entity);
            if(text.Length==0) return "旧图或无面证据";
            var fields=text.Split(new[]{'|'},8);
            if(fields.Length!=8 || fields[0]!="1") return "关联记录无效";
            string state=fields[7].Contains("\"issues\":[]")?"":" · 关联待核";
            return $"成员 [{fields[4]}]  面 [{fields[5]}]"+(fields[6]=="1"?" · 参考":"")+state;
        }

        static string WitnessPoints(Dimension d)
        {
            Point3d[] p;
            if(d is RotatedDimension r) p=new[]{r.XLine1Point,r.XLine2Point};
            else if(d is AlignedDimension a) p=new[]{a.XLine1Point,a.XLine2Point};
            else if(d is DiametricDimension dia) p=new[]{dia.FarChordPoint,dia.ChordPoint};
            else if(d is RadialDimension rad) p=new[]{rad.Center,rad.ChordPoint};
            else if(d is Point3AngularDimension ang) p=new[]{ang.XLine1Point,ang.XLine2Point,ang.CenterPoint};
            else if(d is OrdinateDimension ord) p=new[]{ord.Origin,ord.DefiningPoint};
            else throw new InvalidDataException("Unknown native type "+d.GetType().Name);
            return string.Join(",",p.SelectMany(v=>new[]{v.X,v.Y}).Select(v=>v.ToString("R",CultureInfo.InvariantCulture)));
        }

        // Diagnostics are opt-in. Record the actual host coordinates and
        // measurements, not the intended values copied into extended data.
        public static string EvidenceRow(Dimension dim)
        {
            var t=Metadata(dim);
            if(t.Length<4) throw new InvalidDataException("Missing AXIS dimension ID");
            var refs=string.Join(",",t.Skip(4).Select(x=>x.Value.ToString()));
            return string.Join("\t",t[1].Value,t[2].Value,refs,dim.GetType().Name,
                Nominal(dim).ToString("R",CultureInfo.InvariantCulture),WitnessPoints(dim),
                dim.Handle,dim.DimensionText??"",GeometryEvidence(dim));
        }

        [CommandMethod("AXISLOCATE", CommandFlags.Modal | CommandFlags.Redraw)]
        public void Locate()
        {
            var doc=Application.DocumentManager.MdiActiveDocument;
            var ed=doc.Editor;
            var db=doc.Database;
            var prompt=ed.GetString("\n尺寸或特征编号 <首个工程尺寸>: ");
            if(prompt.Status!=PromptStatus.OK && prompt.Status!=PromptStatus.None) return;
            var key=(prompt.StringResult??"").Trim();
            using(var tx=db.TransactionManager.StartOpenCloseTransaction())
            {
                var space=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db),OpenMode.ForRead);
                var dimensions=space.Cast<ObjectId>().Select(id=>tx.GetObject(id,OpenMode.ForRead))
                    .OfType<Dimension>().Where(d=>d.Layer=="AX_DIM")
                    .Select(d=>new {Dim=d, Tags=Metadata(d)}).Where(x=>x.Tags.Length>=4)
                    .OrderByDescending(x=>x.Tags[1].Value.ToString().StartsWith("D")).ToList();
                var hit=dimensions.FirstOrDefault(x=>key.Length==0 || x.Tags.Any(t=>
                    t.TypeCode==1000 && String.Equals(t.Value.ToString(),key,StringComparison.OrdinalIgnoreCase)));
                if(hit==null)
                {
                    // Table measurements remain editable DBText. Do not report
                    // provisional rows as native or approved dimensions.
                    foreach(ObjectId id in space)
                    {
                        if(!(tx.GetObject(id,OpenMode.ForRead) is DBText label)) continue;
                        using(var info=label.GetXDataForApplication("AXIS_REGISTER"))
                        {
                            var fields=info?.AsArray();
                            if(fields==null || fields.Length!=5 || !fields.Skip(1).Take(2).Any(f=>
                                String.Equals(f.Value.ToString(),key,StringComparison.OrdinalIgnoreCase))) continue;
                            var box=label.GeometricExtents;
                            double pad=label.Height*8;
                            var border=new Vector3d(pad,pad,0);
                            FitSheet(ed,new Extents3d(box.MinPoint-border,box.MaxPoint+border));
                            ed.SetImpliedSelection(new[]{id});
                            var state=Convert.ToInt32(fields[4].Value)==0 ? "表列" : "待复核";
                            ed.WriteMessage($"\nAXIS {state} {fields[1].Value} {fields[2].Value}  {label.TextString}\n");
                            ed.WriteMessage("\n"+EvidenceTitle(label)+"\n");
                            ed.UpdateScreen();
                            return;
                        }
                    }
                    ed.WriteMessage("\nAXIS 未找到关联的尺寸对象。");
                    return;
                }
                var d=hit.Dim;
                var extents=d.GeometricExtents;
                double margin=Math.Max(1,Math.Abs(d.Dimtxt*d.Dimscale)*9);
                var v=new Vector3d(margin,margin,0);
                FitSheet(ed,new Extents3d(extents.MinPoint-v,extents.MaxPoint+v));
                ed.SetImpliedSelection(new[]{d.ObjectId});
                ed.WriteMessage($"\nAXIS_SELECTED id={hit.Tags[1].Value} feature={hit.Tags[2].Value} type={d.GetType().Name} value={Nominal(d):0.####} handle={d.Handle}\n");
                ed.WriteMessage("\n"+EvidenceTitle(d)+"\n");
                ed.UpdateScreen();
            }
        }

        [CommandMethod("AXISCHECK")]
        public void Check()
        {
            var doc = Application.DocumentManager.MdiActiveDocument;
            try
            {
              using (var tr=doc.Database.TransactionManager.StartTransaction())
              {
                var model=(BlockTableRecord)tr.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(doc.Database),OpenMode.ForRead);
                var dims=model.Cast<ObjectId>().Select(id=>tr.GetObject(id,OpenMode.ForRead) as Dimension)
                     .Where(d=>d!=null && d.Layer=="AX_DIM").ToList();
                // Newly cloned dimensions may have no cached measurement. Ask AutoCAD to
                // compute it in a writable transaction, then discard the cache changes.
                var values=string.Join(", ",dims.Select(d=>{
                    tr.GetObject(d.ObjectId,OpenMode.ForWrite);
                    double value = Nominal(d);
                    return value.ToString("0.####",CultureInfo.InvariantCulture);
                }));
                var notes=(DBDictionary)tr.GetObject(doc.Database.NamedObjectsDictionaryId,OpenMode.ForRead);
                foreach(DBDictionaryEntry item in notes)
                    if(item.Key.StartsWith("AXIS_REVIEW",StringComparison.Ordinal))
                        using(var data=((Xrecord)tr.GetObject(item.Value,OpenMode.ForRead)).Data)
                            doc.Editor.WriteMessage("\nAXIS_ENGINEERING "+data.AsArray()[0].Value);
                doc.Editor.WriteMessage($"\nAXIS_CHECK dimensions={dims.Count} measured_mm=[{values}]");
                var linked=dims.Select(d=>new {Dim=d, Tags=Metadata(d)}).Where(p=>p.Tags.Length>=4).ToList();
                int mismatches=linked.Count(p=>Math.Abs(Convert.ToDouble(p.Tags[3].Value)-Nominal(p.Dim))>.0002);
                int live=dims.Count(d=>HasGraphics(tr,d));
                doc.Editor.WriteMessage($"\nAXIS_LINKS linked={linked.Count} live={live} errors={mismatches}\n");
                int proven=0, invalid=0;
                foreach(var pair in linked)
                {
                    var proof=GeometryEvidence(pair.Dim);
                    if(proof=="") continue;
                    var fields=proof.Split(new[]{'|'},8);
                    var refs=string.Join(",",pair.Tags.Skip(2).Where(t=>t.TypeCode==1000).Select(t=>t.Value.ToString()));
                    if(fields.Length!=8 || fields[0]!="1" || fields[1]!=pair.Tags[1].Value.ToString() ||
                        fields[2]!=pair.Tags[2].Value.ToString() || fields[4]!=refs ||
                        !fields[7].Contains("\"issues\":[]")) invalid++;
                    else proven++;
                }
                doc.Editor.WriteMessage($"\nAXIS_BREP attached={proven+invalid} flagged={invalid} absent={dims.Count-proven-invalid}\n");
                if(Environment.GetEnvironmentVariable("AXIS_TRACE_BREP")=="1")
                {
                    using(var file=new FileStream(Path.Combine(Path.GetDirectoryName(doc.Name),"axis-native.tsv"),FileMode.CreateNew,FileAccess.Write))
                    using(var stream=new StreamWriter(file,System.Text.Encoding.UTF8))
                        foreach(var p in linked) stream.WriteLine(EvidenceRow(p.Dim));
                }
                if (Environment.GetEnvironmentVariable("AXIS_TRACE_LEADERS")=="1")
                {
                    foreach (var pair in linked)
                    {
                        var labelBlock=(BlockTableRecord)tr.GetObject(pair.Dim.DimBlockId,OpenMode.ForRead);
                        foreach (ObjectId id in labelBlock)
                        {
                            var ent=(Entity)tr.GetObject(id,OpenMode.ForRead);
                            if (!ent.Visible || !(ent is MText || ent is DBText)) continue;
                            var ext=ent.GeometricExtents;
                            doc.Editor.WriteMessage(string.Format(CultureInfo.InvariantCulture,
                                "\nAXIS_LABEL {0} {1:F5} {2:F5} {3:F5} {4:F5}",pair.Tags[1].Value,
                                ext.MinPoint.X,ext.MinPoint.Y,ext.MaxPoint.X,ext.MaxPoint.Y));
                        }
                    }
                    int index=0;
                    foreach (var dim in dims.OfType<DiametricDimension>())
                    {
                        var block=(BlockTableRecord)tr.GetObject(dim.DimBlockId,OpenMode.ForRead);
                        foreach (ObjectId id in block)
                        {
                            var obj=(Entity)tr.GetObject(id,OpenMode.ForRead);
                            if (!obj.Visible) continue;
                            void Segment(Point3d a,Point3d b)
                            {
                                if (a.DistanceTo(b)>1e-7)
                                    doc.Editor.WriteMessage(string.Format(CultureInfo.InvariantCulture,
                                        "\nAXIS_EDGE {0} {1:F6} {2:F6} {3:F6} {4:F6}",index,a.X,a.Y,b.X,b.Y));
                            }
                            if (obj is Line line) Segment(line.StartPoint,line.EndPoint);
                            if (obj is Polyline path)
                                for (int i=1;i<path.NumberOfVertices;i++)
                                    Segment(path.GetPoint3dAt(i-1),path.GetPoint3dAt(i));
                        }
                        index++;
                    }
                }
                tr.Abort();
              }
            }
            catch (System.Exception e) { doc.Editor.WriteMessage("\nAXIS_ERROR " + e.Message); }
        }
    }
}
