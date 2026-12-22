using System;
using System.Diagnostics;
using System.Windows.Forms;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Runtime;
using Acad = Autodesk.AutoCAD.ApplicationServices.Core.Application;
using Trace = System.Diagnostics.Trace;

namespace Axis.Host
{
    // No CUI edits or OS hotkeys. Only handle a foreground AXIS drawing in AutoCAD.
    public sealed class Review : IExtensionApplication
    {
        static bool desktop, showing;
        static Document pending;
        static SheetCanvas activeCanvas;

        public void Initialize()
        {
            using (var p=Process.GetCurrentProcess())
                desktop=p.ProcessName.Equals("acad",StringComparison.OrdinalIgnoreCase);
            if (!desktop) return;
            Acad.PreTranslateMessage+=Shortcut;
            Acad.DocumentManager.DocumentLockModeChanged+=CleanScreen;
        }

        public void Terminate()
        {
            if (!desktop) return;
            Acad.PreTranslateMessage-=Shortcut;
            Acad.DocumentManager.DocumentLockModeChanged-=CleanScreen;
            Acad.Idle-=StartReview;
            pending=null;
        }

        static bool IsSheet(Document doc)
        {
            if (doc==null || !doc.Database.TileMode) return false;
            using (var tx=doc.Database.TransactionManager.StartOpenCloseTransaction())
            {
                var layers=(LayerTable)tx.GetObject(doc.Database.LayerTableId,OpenMode.ForRead);
                // WblockCloneObjects only carries referenced layers. A part with
                // no bolt circle has no AX_PITCH, and an outline has no AX_DIM.
                var styles=(TextStyleTable)tx.GetObject(doc.Database.TextStyleTableId,OpenMode.ForRead);
                return layers.Has("AX_FRAME") && layers.Has("AX_LINE") &&
                       layers.Has("AX_NOTE") && layers.Has("AX_INK") && styles.Has("AX_CN");
            }
        }

        static void Shortcut(object sender,PreTranslateMessageEventArgs e)
        {
            // Only Ctrl + 0 on a ready document. Leave other accelerators and modal
            // windows alone. Don't run a document command from a message callback.
            if (e.Handled || e.Message.message!=0x100) return;
            var key=e.Message.wParam.ToInt64();
            if (key!=(int)Keys.D0 && !(showing && key==(int)Keys.Escape)) return;
            if (key==(int)Keys.D0 && Control.ModifierKeys!=Keys.Control) return;
            try
            {
                if (showing)
                {
                    var form=activeCanvas;
                    if (form!=null && form.IsHandleCreated && !form.IsDisposed)
                    {
                        e.Handled=true;
                        if ((e.Message.lParam.ToInt64() & (1L<<30))==0)
                            form.BeginInvoke(new Action(()=>{ if (!form.IsDisposed) form.Close(); }));
                    }
                    return;
                }
                var doc=Acad.DocumentManager.MdiActiveDocument;
                if (doc==null || !IsSheet(doc)) return;
                e.Handled=true;
                if (!string.IsNullOrEmpty(doc.CommandInProgress)) return;
                if ((e.Message.lParam.ToInt64() & (1L<<30))==0) Queue(doc);
            }
            catch (System.Exception ex) { Trace.TraceWarning(ex.Message); }
        }

        static void CleanScreen(object sender,DocumentLockModeChangedEventArgs e)
        {
            // On hosts that request a document lock for the menu command, route
            // that action too. Do not veto the end-of-command (-name) notification.
            if (showing || !string.Equals(e.GlobalCommandName,"CLEANSCREENON",StringComparison.OrdinalIgnoreCase)) return;
            try
            {
                if (e.Document!=Acad.DocumentManager.MdiActiveDocument || !IsSheet(e.Document)) return;
                e.Veto();
                Queue(e.Document);
            }
            catch (System.Exception ex) { Trace.TraceWarning(ex.Message); }
        }

        static void Queue(Document doc)
        {
            if (pending!=null) return;
            pending=doc;
            Acad.Idle+=StartReview;
        }

        static void StartReview(object sender,EventArgs e)
        {
            Acad.Idle-=StartReview;
            var doc=pending;
            pending=null;
            try
            {
                if (doc!=null && doc==Acad.DocumentManager.MdiActiveDocument && !showing)
                    doc.SendStringToExecute("AXISFOCUS ",false,false,false);
            }
            catch (System.Exception ex) { Trace.TraceWarning(ex.Message); }
        }

        internal static void Open()
        {
            var doc=Acad.DocumentManager.MdiActiveDocument;
            if (showing || doc==null) return;
            try
            {
                if (!IsSheet(doc))
                {
                    doc.Editor.WriteMessage("\nAXIS 请先在模型空间执行 AXISIN。");
                    return;
                }
                var sheet=SheetPicture.Read(doc.Database);
                doc.Editor.WriteMessage($"\nAXIS_REVIEW dimensions={sheet.Dimensions} skipped={sheet.Skipped} symbols_invalid={sheet.SymbolWarnings}\n");
                if (!desktop) return;
                showing=true;
                Show(sheet);
            }
            catch (System.Exception ex) { doc.Editor.WriteMessage("\nAXIS_REVIEW_ERROR "+ex.Message); }
            finally { activeCanvas=null; showing=false; }
        }

        // AcMgd's UI entry points are not available in AcCoreConsole.
        [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
        static void Show(SheetPicture sheet)
        {
            using (var canvas=new SheetCanvas(sheet))
            {
                activeCanvas=canvas;
                Autodesk.AutoCAD.ApplicationServices.Application.ShowModalDialog(canvas);
            }
        }
    }
}
