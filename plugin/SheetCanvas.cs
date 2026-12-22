using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Windows.Forms;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Geometry;
using Gfx=System.Drawing.Graphics;
using Font=System.Drawing.Font;
using Color=System.Drawing.Color;
using Point=System.Drawing.Point;
using Polyline=Autodesk.AutoCAD.DatabaseServices.Polyline;

namespace Axis.Host
{
    // A read-only snapshot of AXIS entities in the open DWG, including the actual
    // dimension block graphics. No DXF, external image or saved file is consulted.
    internal sealed class SheetPicture
    {
        internal sealed class Mark
        {
            internal string Layer,Text;
            internal PointF[] Points;
            internal float Height,Rotation,Radius;
            internal bool Fill;
        }

        internal readonly List<Mark> Marks=new List<Mark>();
        internal RectangleF Bounds;
        internal int Dimensions,Skipped;

        internal static SheetPicture Read(Database db)
        {
            var picture=new SheetPicture();
            var frame=new Extents3d();
            bool found=false;
            using (var tx=db.TransactionManager.StartOpenCloseTransaction())
            {
                var space=(BlockTableRecord)tx.GetObject(SymbolUtilityServices.GetBlockModelSpaceId(db),OpenMode.ForRead);
                foreach (ObjectId id in space)
                {
                    var item=(Entity)tx.GetObject(id,OpenMode.ForRead);
                    if (!item.Layer.StartsWith("AX_",StringComparison.OrdinalIgnoreCase) || !item.Visible) continue;
                    var layer=(LayerTableRecord)tx.GetObject(item.LayerId,OpenMode.ForRead);
                    if (layer.IsFrozen || layer.IsOff) continue;
                    if (item is Curve && item.Layer=="AX_FRAME")
                    {
                        frame.AddExtents(item.GeometricExtents);
                        found=true;
                    }
                    if (item is Dimension dim)
                    {
                        if (dim.DimBlockId.IsNull) throw new InvalidOperationException("存在无图形的尺寸。");
                        var block=(BlockTableRecord)tx.GetObject(dim.DimBlockId,OpenMode.ForRead);
                        int labels=0,lines=0,diameters=0;
                        foreach (ObjectId part in block)
                        {
                            var child=(Entity)tx.GetObject(part,OpenMode.ForRead);
                            if (!child.Visible) continue;
                            if (child is MText || child is DBText) labels++;
                            if (child is Line || child is Polyline) lines++;
                            picture.Add(child,child.Layer=="0" ? dim.Layer : child.Layer,
                                        dim.DimBlockPosition-Point3d.Origin);
                            if ((child is MText || child is DBText) && picture.Marks.Count>0)
                            {
                                var text=picture.Marks[picture.Marks.Count-1].Text ?? "";
                                foreach (char c in text) if (c=='Ø' || c=='⌀') diameters++;
                            }
                        }
                        if (labels==0 || lines==0) throw new InvalidOperationException("标注的线条或文字不完整。");
                        if (dim is DiametricDimension && diameters!=1) picture.SymbolWarnings++;
                        picture.Dimensions++;
                    }
                    else picture.Add(item,item.Layer,default(Vector3d));
                }
            }
            if (!found) throw new InvalidOperationException("当前图中未找到 AXIS 图框。");
            var a=frame.MinPoint;
            var b=frame.MaxPoint;
            picture.Bounds=RectangleF.FromLTRB((float)a.X,(float)-b.Y,(float)b.X,(float)-a.Y);
            if (picture.Bounds.Width<=0 || picture.Bounds.Height<=0)
                throw new InvalidOperationException("图框边界异常。");
            return picture;
        }

        internal int SymbolWarnings;

        void Add(Entity ent,string layer,Vector3d delta)
        {
            PointF At(Point3d p)=>new PointF((float)(p.X+delta.X),(float)(-p.Y-delta.Y));
            var mark=new Mark{ Layer=layer };
            if (ent is Line line)
                mark.Points=new[]{At(line.StartPoint),At(line.EndPoint)};
            else if (ent is Polyline path)
            {
                int n=path.NumberOfVertices;
                if (n<2) return;
                mark.Points=new PointF[n+(path.Closed?1:0)];
                for (int i=0;i<mark.Points.Length;i++) mark.Points[i]=At(path.GetPoint3dAt(i%n));
            }
            else if (ent is Hatch fill)
            {
                var fragments=new DBObjectCollection();
                fill.Explode(fragments);
                foreach (DBObject obj in fragments)
                {
                    using (obj)
                        if (obj is Entity part) Add(part,fill.Layer,delta);
                }
                return;
            }
            else if (ent is Arc arc)
            {
                int steps=Math.Max(8,(int)Math.Ceiling(arc.TotalAngle*32));
                mark.Points=new PointF[steps+1];
                for (int i=0;i<=steps;i++) mark.Points[i]=At(arc.GetPointAtParameter(
                    arc.StartParam+(arc.EndParam-arc.StartParam)*i/steps));
            }
            else if (ent is Circle circle)
            {
                mark.Points=new[]{At(circle.Center)};
                mark.Radius=(float)circle.Radius;
            }
            else if (ent is Solid solid)
            {
                mark.Points=new[]{At(solid.GetPointAt(0)),At(solid.GetPointAt(1)),
                                  At(solid.GetPointAt(3)),At(solid.GetPointAt(2))};
                mark.Fill=true;
            }
            else if (ent is DBText || ent is MText)
            {
                double height,rotation;
                string text;
                if (ent is MText mt) { text=mt.Text; height=mt.TextHeight; rotation=mt.Rotation; }
                else { var dt=(DBText)ent; text=dt.TextString; height=dt.Height; rotation=dt.Rotation; }
                if (string.IsNullOrWhiteSpace(text)) return;
                var box=ent.GeometricExtents;
                mark.Points=new[]{At(box.MinPoint+(box.MaxPoint-box.MinPoint)*.5)};
                mark.Text=text.Replace("%%c","Ø").Replace("%%C","Ø").Replace("∅","Ø");
                mark.Height=(float)height;
                mark.Rotation=(float)(-rotation*180/Math.PI);
            }
            else
            {
                if (!(ent is DBPoint)) Skipped++;
                return;
            }
            Marks.Add(mark);
        }
    }

    internal sealed class SheetCanvas : Form
    {
        readonly SheetPicture sheet;
        readonly Font ui=new Font("Microsoft YaHei UI",10);
        readonly Font brand=new Font("Segoe UI",12,FontStyle.Bold);
        readonly StringFormat centered=new StringFormat { Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center };
        readonly Color cyan=Color.FromArgb(78,221,235);
        const int Bar=48;
        float scale=1,fit=1,x,y;
        Point drag;
        bool moving;

        internal SheetCanvas(SheetPicture picture)
        {
            sheet=picture;
            Text="AXIS · 全屏审图";
            FormBorderStyle=FormBorderStyle.None;
            StartPosition=FormStartPosition.CenterParent;
            WindowState=FormWindowState.Maximized;
            ShowInTaskbar=false;
            DoubleBuffered=true;
            KeyPreview=true;
            BackColor=Color.FromArgb(12,20,30);
            Shown+=(s,e)=>{ Fit(); Activate(); Focus(); };
            Resize+=(s,e)=>Fit();
            MouseDown+=(s,e)=>{
                if (e.Button==MouseButtons.Right || (e.Y<Bar && e.X>ClientSize.Width-100)) { Close(); return; }
                moving=Capture=true;
                drag=e.Location;
                Cursor=Cursors.SizeAll;
            };
            MouseUp+=(s,e)=>{ moving=Capture=false; Cursor=Cursors.Default; };
            MouseMove+=(s,e)=>{
                if (!moving) return;
                x+=e.X-drag.X; y+=e.Y-drag.Y; drag=e.Location; Invalidate();
            };
            MouseDoubleClick+=(s,e)=>Fit();
            MouseWheel+=(s,e)=>Zoom(e.Delta>0?1.25f:.8f,e.Location);
        }

        void Fit()
        {
            var b=sheet.Bounds;
            if (ClientSize.Height<Bar+56 || ClientSize.Width<60) return;
            scale=fit=Math.Min((ClientSize.Width-48)/b.Width,(ClientSize.Height-Bar-44)/b.Height);
            x=(ClientSize.Width-scale*b.Width)*.5f-b.X*scale;
            y=(ClientSize.Height+Bar-scale*b.Height)*.5f-b.Y*scale;
            Invalidate();
        }

        void Zoom(float factor,Point center)
        {
            var next=Math.Max(fit*.5f,Math.Min(fit*40,scale*factor));
            x=center.X+(x-center.X)*next/scale;
            y=center.Y+(y-center.Y)*next/scale;
            scale=next;
            Invalidate();
        }

        protected override bool ProcessCmdKey(ref Message msg,Keys keys)
        {
            if (keys==Keys.Escape || keys==(Keys.Control|Keys.D0)) { Close(); return true; }
            if (keys==Keys.Home || keys==Keys.Space) { Fit(); return true; }
            return base.ProcessCmdKey(ref msg,keys);
        }

        Color Ink(string layer)
        {
            switch (layer)
            {
                case "AX_DIM": return cyan;
                case "AX_CENTER": return Color.FromArgb(106,155,205);
                case "AX_PITCH": return Color.FromArgb(84,217,162);
                case "AX_CUT": return Color.FromArgb(255,175,87);
                case "AX_HATCH": case "AX_HIDDEN": return Color.FromArgb(116,139,158);
                case "AX_NOTE": return Color.FromArgb(170,189,209);
                case "AX_FRAME": return Color.FromArgb(193,210,223);
                default: return Color.FromArgb(236,243,249);
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Gfx g=e.Graphics;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
            using (var brush=new SolidBrush(cyan))
            using (var pen=new Pen(cyan,1))
            {
                var fonts=new Dictionary<float,Font>();
                try
                {
                    foreach (var mark in sheet.Marks)
                    {
                        var pts=Array.ConvertAll(mark.Points,p=>new PointF(p.X*scale+x,p.Y*scale+y));
                        var p0=pts[0];
                        brush.Color=pen.Color=Ink(mark.Layer);
                        pen.DashStyle=mark.Layer=="AX_CENTER" || mark.Layer=="AX_CUT" ? DashStyle.DashDot :
                            mark.Layer=="AX_PITCH" || mark.Layer=="AX_HIDDEN" ? DashStyle.Dash : DashStyle.Solid;
                        pen.Width=mark.Layer=="AX_LINE"?1.35f:1;
                        if (mark.Text!=null)
                        {
                            if (p0.X < -ClientSize.Width || p0.X>ClientSize.Width*2 ||
                                p0.Y < -ClientSize.Height || p0.Y>ClientSize.Height*2) continue;
                            float size=Math.Max(7,Math.Min(700,mark.Height*scale*1.24f));
                            if (!fonts.TryGetValue(size,out var f))
                                fonts.Add(size,f=new Font("Microsoft YaHei UI",size,GraphicsUnit.Pixel));
                            var state=g.Save();
                            g.TranslateTransform(p0.X,p0.Y);
                            g.RotateTransform(mark.Rotation);
                            g.DrawString(mark.Text,f,brush,0,0,centered);
                            g.Restore(state);
                        }
                        else if (mark.Radius>0)
                        {
                            float r=mark.Radius*scale;
                            g.DrawEllipse(pen,p0.X-r,p0.Y-r,2*r,2*r);
                        }
                        else if (mark.Fill) g.FillPolygon(brush,pts);
                        else if (pts.Length>=2) g.DrawLines(pen,pts);
                    }
                }
                finally { foreach (var f in fonts.Values) f.Dispose(); }
                brush.Color=Color.FromArgb(23,36,52);
                g.FillRectangle(brush,0,0,ClientSize.Width,Bar);
                brush.Color=cyan;
                g.DrawString("AXIS",brand,brush,22,11);
                g.DrawString("退出  Esc",ui,brush,ClientSize.Width-86,14);
                string warning=sheet.Skipped>0?$"   ·   {sheet.Skipped} 个图元未预览":"";
                g.DrawString($"全屏审图    /    当前图纸    ·    {sheet.Dimensions} 个原生尺寸    ·    {scale/fit:P0}{warning}",
                             ui,Brushes.White,93,14);
                if (ClientSize.Width>1000)
                    g.DrawString("滚轮缩放      拖动平移      双击复位",ui,Brushes.LightSteelBlue,ClientSize.Width-392,14);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) { brand.Dispose(); ui.Dispose(); centered.Dispose(); }
            base.Dispose(disposing);
        }
    }
}
