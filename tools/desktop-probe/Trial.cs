// Desktop-only verification. The regular production plug-in does not reference this assembly.
using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Drawing.Imaging;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Geometry;
using Autodesk.AutoCAD.Runtime;
using App=Autodesk.AutoCAD.ApplicationServices.Core.Application;
using Axis.Host;

[assembly: CommandClass(typeof(Axis.Probe.Trial))]
namespace Axis.Probe
{
    public class Trial
    {
        static string Root => Path.GetFullPath(Path.Combine(Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location),@"..\.."));
        static string Out => Path.Combine(Root,"out");
        static string Report => Path.Combine(Root,"live.tsv");
        static void Record(string line) => File.AppendAllText(Report,line+Environment.NewLine,Encoding.UTF8);

        static void Snapshot(Document doc,string folder,string name)
        {
            doc.Editor.Regen();
            doc.Editor.UpdateScreen();
            try
            {
                using(var preview=doc.CapturePreviewImage(2160,1440))
                    preview.Save(Path.Combine(folder,name+".png"),ImageFormat.Png);
            }
            catch(System.Exception e) { Record("preview_error\t"+name+"\t"+e.Message); }
        }

        static double ReadValue(Dimension d)
        {
            var v=d.Measurement;
            if(d is Point3AngularDimension || d is LineAngularDimension2) v=v*180/Math.PI;
            return d is OrdinateDimension?Math.Abs(v):v;
        }

        static void Verify(Document doc,string folder,string phase,int expected)
        {
            if(App.DocumentManager.MdiActiveDocument!=doc) throw new InvalidOperationException("Document changed");
            var db=doc.Database;
            var editor=doc.Editor;
            if(db.Insunits!=UnitsValue.Millimeters) throw new InvalidDataException("Units");
            using(var tx=db.TransactionManager.StartTransaction())
            {
                var space=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db),OpenMode.ForRead);
                var dims=space.Cast<ObjectId>().Select(id=>tx.GetObject(id,OpenMode.ForRead)).OfType<Dimension>()
                              .Where(d=>d.Layer=="AX_DIM").ToArray();
                if(dims.Length!=expected) throw new InvalidDataException("Missing dimension objects "+dims.Length+"/"+expected);
                Dimension picked=null;
                string source="";
                string witness=Path.Combine(folder,"links.tsv");
                var wanted=File.Exists(witness) ? File.ReadAllLines(witness)
                    .Select(row=>row.Split('\t')).ToDictionary(row=>row[0],row=>row[1]) : null;
                if(wanted!=null && wanted.Count!=expected)
                    throw new InvalidDataException("Incomplete dimension manifest");
                double error=0;
                var rows=new System.Collections.Generic.List<string>();
                string targetFile=Path.Combine(folder,"target.txt");
                var target=File.Exists(targetFile)?File.ReadAllText(targetFile).Trim():"";
                foreach(var dim in dims)
                {
                    if(!dim.Visible || dim.DimBlockId.IsNull) throw new InvalidDataException("Dimension hidden");
                    var block=(BlockTableRecord)tx.GetObject(dim.DimBlockId,OpenMode.ForRead);
                    var members=block.Cast<ObjectId>().Select(id=>tx.GetObject(id,OpenMode.ForRead)).OfType<Entity>().Where(e=>e.Visible).ToList();
                    if(!members.Any(e=>e is MText || e is DBText) || !members.Any(e=>e is Curve))
                        throw new InvalidDataException("Missing visible label or geometry");
                    using(var tags=dim.GetXDataForApplication("AXIS"))
                    {
                        if(tags==null) throw new InvalidDataException("No feature link");
                        var data=tags.AsArray();
                        var id=data[1].Value.ToString();
                        if(wanted!=null && (!wanted.TryGetValue(id,out string feature) ||
                            feature!=data[2].Value.ToString() || !wanted.Remove(id)))
                            throw new InvalidDataException("Mismatched dimension/feature "+id);
                        tx.GetObject(dim.ObjectId,OpenMode.ForWrite);
                        error=Math.Max(error,Math.Abs(ReadValue(dim)-Convert.ToDouble(data[3].Value)));
                        rows.Add(Commands.EvidenceRow(dim));
                        if(picked==null || (target=="" && !source.StartsWith("D") && id.StartsWith("D")) || id==target)
                        {picked=dim;source=id+"/"+data[2].Value;}
                    }
                }
                if(error>.0002) throw new InvalidDataException("Measurement differs by "+error);
                if(wanted!=null && wanted.Count!=0) throw new InvalidDataException("Missing links");
                if(target!="" && !source.StartsWith(target+"/")) throw new InvalidDataException("Target not selected");
                File.WriteAllLines(Path.Combine(folder,phase+"-native.tsv"),rows,Encoding.UTF8);
                var bounds=picked.GeometricExtents;
                var center=bounds.MinPoint+(bounds.MaxPoint-bounds.MinPoint)*.5;
                using(var view=editor.GetCurrentView())
                {
                    double aspect=view.Width/view.Height;
                    view.Height=Math.Max(55*Math.Max(.1,picked.Dimscale),
                        Math.Max((bounds.MaxPoint.X-bounds.MinPoint.X)/aspect,bounds.MaxPoint.Y-bounds.MinPoint.Y)*2);
                    view.Width=view.Height*aspect;
                    view.ViewDirection=Vector3d.ZAxis;
                    view.ViewTwist=0;
                    view.Target=Point3d.Origin;
                    view.CenterPoint=new Point2d(center.X,center.Y);
                    editor.SetCurrentView(view);
                }
                editor.SetImpliedSelection(new[]{picked.ObjectId});
                var selected=editor.SelectImplied();
                bool live=selected.Status==PromptStatus.OK && selected.Value.GetObjectIds().Contains(picked.ObjectId);
                Record(string.Join("\t",Path.GetFileName(folder),phase,dims.Length,source,picked.GetType().Name,picked.Handle,
                    ReadValue(picked).ToString("0.######",CultureInfo.InvariantCulture),
                    error.ToString("0.########",CultureInfo.InvariantCulture),live,doc.Name));
                if(!live) throw new InvalidDataException("Native selection unavailable");
                tx.Commit();
            }
            Snapshot(doc,folder,phase+"-detail");
        }

        // The review run leaves each full DWG framed on the requested sheet.
        // A two-panel comparison uses both original-scale frames together.
        static void ShowLayout(Document doc,string folder,string phase)
        {
            var spec=Path.Combine(folder,"layout.txt");
            if(!File.Exists(spec)) return;
            string[] fields=File.ReadAllText(spec).Trim().Split('\t');
            int wanted=int.Parse(fields[0]);
            using(var tx=doc.Database.TransactionManager.StartOpenCloseTransaction())
            {
                var model=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(doc.Database),OpenMode.ForRead);
                var objects=model.Cast<ObjectId>().Select(id=>tx.GetObject(id,OpenMode.ForRead)).ToList();
                var frames=objects.OfType<Polyline>().Where(p=>p.Layer=="AX_FRAME" && p.NumberOfVertices>=5)
                    .Select(o=>o.GeometricExtents).OrderBy(e=>e.MinPoint.X).ToList();
                if(frames.Count!=int.Parse(fields[1])) throw new InvalidDataException("Frame count "+frames.Count);
                int linked=0;
                var records=new System.Collections.Generic.List<string>();
                foreach(var t in objects.OfType<DBText>())
                    using(var info=t.GetXDataForApplication("AXIS_REGISTER"))
                    {
                        if(info==null) continue;
                        if(!t.Visible || string.IsNullOrWhiteSpace(t.TextString) || info.AsArray().Length!=5)
                            throw new InvalidDataException("Missing register entry");
                        var fields0=info.AsArray();
                        records.Add(string.Join("\t",fields0[1].Value,fields0[2].Value,
                            Convert.ToDouble(fields0[3].Value).ToString("R",CultureInfo.InvariantCulture),fields0[4].Value,
                            t.TextString,Commands.GeometryEvidence(t)));
                        linked++;
                    }
                if(linked!=int.Parse(fields[2])) throw new InvalidDataException("Register count "+linked);
                File.WriteAllLines(Path.Combine(folder,phase+"-register.tsv"),records,Encoding.UTF8);
                var cells=new System.Collections.Generic.List<string>();
                foreach(var t in objects.OfType<DBText>())
                using(var info=t.GetXDataForApplication("AXIS_CELL"))
                using(var wall=t.GetXDataForApplication("AXIS_HOLE"))
                {
                    if(info==null) continue;
                    var address=info.AsArray();
                    if(address.Length!=5 || !t.Visible) throw new InvalidDataException("Invalid coordinate cell");
                    var evidence=wall==null ? "" : string.Join(",",wall.AsArray().Skip(1)
                        .Select(v=>Convert.ToString(v.Value,CultureInfo.InvariantCulture)));
                    cells.Add(string.Join("\t",address[1].Value,address[2].Value,address[3].Value,t.TextString,evidence));
                }
                File.WriteAllLines(Path.Combine(folder,phase+"-cells.tsv"),cells,Encoding.UTF8);
                var bounds=frames[Math.Max(0,wanted-1)];
                if(wanted==0) bounds.AddExtents(frames.Last());
                var size=bounds.MaxPoint-bounds.MinPoint;
                var center=bounds.MinPoint+size*.5;
                doc.Editor.SetImpliedSelection(Array.Empty<ObjectId>());
                using(var view=doc.Editor.GetCurrentView())
                {
                    var aspect=view.Width/view.Height;
                    view.Height=Math.Max(size.Y/.74,size.X*1.06/aspect);
                    view.Width=view.Height*aspect;
                    view.ViewDirection=Vector3d.ZAxis;
                    view.ViewTwist=0;
                    view.Target=Point3d.Origin;
                    view.CenterPoint=new Point2d(center.X,center.Y-.10*view.Height);
                    doc.Editor.SetCurrentView(view);
                }
                tx.Commit();
            }
            Snapshot(doc,folder,phase+"-layout");
        }

        // This experiment runs only on a separate disposable copy. A feature ID
        // and editable measurement do not in themselves establish DIMASSOC.
        static void MoveEdge(Document doc, bool change)
        {
            using(var tx=doc.Database.TransactionManager.StartTransaction())
            {
                var model=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(doc.Database),OpenMode.ForRead);
                var objects=model.Cast<ObjectId>().Select(id=>tx.GetObject(id,OpenMode.ForRead)).ToList();
                var d=objects.OfType<RotatedDimension>().First(x=>x.Layer=="AX_DIM");
                tx.GetObject(d.ObjectId,OpenMode.ForWrite);
                var key=d.XLine2Point;
                var edge=objects.OfType<Line>().Where(l=>l.Layer=="AX_LINE" && Math.Abs(l.Delta.X)<.0001)
                    .OrderBy(l=>l.GetClosestPointTo(key,false).DistanceTo(key)).First();
                if(change)
                {
                    if(edge.GetClosestPointTo(key,false).DistanceTo(key)>.0001)
                        throw new InvalidDataException("No boundary at the extension point");
                    edge.UpgradeOpen();
                    edge.TransformBy(Matrix3d.Displacement(Vector3d.XAxis*2));
                }
                Record(string.Join("\t","MOVE_COPY",change?"changed":"reopened",edge.Handle,edge.StartPoint.X,
                    d.Handle,d.XLine1Point.X,d.XLine2Point.X,ReadValue(d)));
                tx.Commit();
            }
            doc.Editor.Regen();
        }

#if RECHECK
        // Resume just the scratch experiment, in the same desktop instance.
        [CommandMethod("AXISRECHECK",CommandFlags.Session)]
        public void CheckCopy()
        {
            var docs=App.DocumentManager;
            string env=Environment.GetEnvironmentVariable("AXIS_PROBE");
            if(env==null || !String.Equals(Root.TrimEnd('\\'),Path.GetFullPath(env).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase)
                || !File.Exists(Report))return;
            try
            {
                Record("RESUME\t"+System.Diagnostics.Process.GetCurrentProcess().Id);
                foreach(var line in File.ReadAllLines(Path.Combine(Root,"cases.tsv")))
                {
                    var entry=line.Split('\t');
                    var folder=Path.Combine(Out,entry[0]);
                    if(!File.Exists(Path.Combine(folder,"experiment")))continue;
                    var dwg=Path.Combine(folder,"AXIS-"+entry[0]+".dwg");
                    var scratch=Path.Combine(folder,"edit-"+Guid.NewGuid().ToString("N").Substring(0,6)+".dwg");
                    File.Copy(dwg,scratch,false);
                    var copy=docs.Open(scratch,false);
                    docs.MdiActiveDocument=copy;
                    using(copy.LockDocument())MoveEdge(copy,true);
                    copy.CloseAndSave(scratch);
                    var test=docs.Open(scratch,false);
                    docs.MdiActiveDocument=test;
                    using(test.LockDocument())MoveEdge(test,false);
                    test.CloseAndDiscard();
                    Record("EDIT_FILE\t"+scratch);
                    var reopened=docs.Open(dwg,false);
                    docs.MdiActiveDocument=reopened;
                    using(reopened.LockDocument())
                    {
                        Snapshot(reopened,folder,"opened");
                        Verify(reopened,folder,"reopen",int.Parse(entry[1]));
                    }
                }
                Record("DONE");
            }
            catch(System.Exception e){Record("RECHECK_FAILED\t"+e);}
        }
#else
        [CommandMethod("AXISRUNTEST",CommandFlags.Session)]
        public void Run()
        {
            string env=Environment.GetEnvironmentVariable("AXIS_PROBE");
            var docs=App.DocumentManager;
            if(env==null || !String.Equals(Root.TrimEnd('\\'),Path.GetFullPath(env).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase)
               || !File.Exists(Path.Combine(Root,"cases.tsv")) || File.Exists(Report)) return;
            var host=new Commands();
            try
            {
                Record("AutoCAD desktop\t"+App.Version+"\t"+System.Diagnostics.Process.GetCurrentProcess().Id);
                foreach(var line in File.ReadAllLines(Path.Combine(Root,"cases.tsv")))
                {
                    var parts=line.Trim().Split('\t');
                    if(parts.Length!=2 || !System.Text.RegularExpressions.Regex.IsMatch(parts[0],"^[A-Za-z0-9-]+$"))
                        throw new InvalidDataException("Unexpected test ID");
                    string folder=Path.Combine(Out,parts[0]);
                    int count=int.Parse(parts[1]);
                    string source=Path.Combine(folder,"sheet.dxf");
                    string dwg=Path.Combine(folder,"sheet.dwg");
                    if(!File.Exists(source) || File.Exists(dwg)) throw new InvalidDataException("Source or output path");
                    File.Copy(source,Path.Combine(Out,"latest.dxf"),true);
                    var before=Path.Combine(folder,"P0-"+parts[0]+".dwg");
                    if(File.Exists(before))
                    {
                        var prior=docs.Open(before,false);
                        docs.MdiActiveDocument=prior;
                        using(prior.LockDocument()) Snapshot(prior,folder,"previous");
                    }
                    var doc=docs.Add(Path.Combine(Root,"blank.dwt"));
                    docs.MdiActiveDocument=doc;
                    using(doc.LockDocument())
                    {
                        if(File.Exists(Path.Combine(folder,"experiment")))
                        {
                            var latest=Path.Combine(Out,"latest.dxf");
                            try
                            {
                                File.AppendAllText(latest,"\n");
                                host.Import();
                                using(var tx=doc.Database.TransactionManager.StartTransaction())
                                {
                                    var model=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(doc.Database),OpenMode.ForRead);
                                    if(model.Cast<ObjectId>().Any()) throw new InvalidDataException("Changed file admitted");
                                    Record("REJECT_CHANGED\tno entities");
                                    tx.Commit();
                                }
                            }
                            finally { File.Copy(source,latest,true); }
                        }
                        host.Import();
                        Snapshot(doc,folder,"immediate");
                        Verify(doc,folder,"import",count);
                        ShowLayout(doc,folder,"import");
                        host.Check();
                        host.WriteDrawing();
                    }
                    if(!File.Exists(dwg)) throw new InvalidDataException("No DWG "+parts[0]);
                    // Only the untitled document just created by this loop is disposable.
                    if(docs.MdiActiveDocument!=doc) throw new InvalidOperationException("Selection changed");
                    doc.CloseAndDiscard();
                    if(File.Exists(Path.Combine(folder,"keep")))
                    {
                        // Retain the original output and open an identical, human-readable tab.
                        var named=Path.Combine(folder,"AXIS-"+parts[0]+".dwg");
                        File.Copy(dwg,named,false);
                        dwg=named;
                    }
                    if(File.Exists(Path.Combine(folder,"experiment")))
                    {
                        string scratch=Path.Combine(folder,"edge-experiment.dwg");
                        File.Copy(dwg,scratch,false);
                        var copy=docs.Open(scratch,false);
                        docs.MdiActiveDocument=copy;
                        using(copy.LockDocument()) MoveEdge(copy,true);
                        copy.CloseAndSave(scratch);
                        var test=docs.Open(scratch,false);
                        docs.MdiActiveDocument=test;
                        using(test.LockDocument()) MoveEdge(test,false);
                        test.CloseAndDiscard();
                    }
                    var reopened=docs.Open(dwg,false);
                    docs.MdiActiveDocument=reopened;
                    using(reopened.LockDocument())
                    {
                        Snapshot(reopened,folder,"opened");
                        Verify(reopened,folder,"reopen",count);
                        ShowLayout(reopened,folder,"reopen");
                    }
                    if(!File.Exists(Path.Combine(folder,"keep")) && docs.MdiActiveDocument==reopened)
                        reopened.CloseAndDiscard();
                }
                Record("DONE");
                docs.MdiActiveDocument.Editor.WriteMessage("\nAXIS_DESKTOP_VERIFIED\n");
            }
            catch(System.Exception e)
            {
                Record("FAILED\t"+e);
                docs.MdiActiveDocument.Editor.WriteMessage("\nAXIS_DESKTOP_ERROR "+e.Message+"\n");
            }
        }
#endif
    }
}
