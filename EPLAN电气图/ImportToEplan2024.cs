// =====================================================================
//  EPLAN Electric P8 2024 功能区(RibbonBar)脚本：批量导入 6 张 A3 DXF 图纸
//  适用版本：EPLAN Electric P8 2022 / 2023 / 2024（新版 Ribbon 功能区界面）
//  使用前提：
//    1. 先在 EPLAN 2024 中用国标模板 GB_bas001.zw9 新建并打开项目；
//    2. 在左侧“页导航器”中预先建好第 1 ~ 6 页（页类型：原理图多线，页名 1~6）；
//    3. 顶部功能区：工具(或扩展程序) → 脚本 → 加载 → 选择本文件 ImportToEplan2024.cs；
//    4. 顶部功能区右侧会出现【毕设工具】选项卡 → 点击【批量导入6张DXF】。
// =====================================================================

using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using Eplan.EplApi.ApplicationFramework;
using Eplan.EplApi.Gui;
using Eplan.EplApi.Scripting;

public class GardenIrrigationEplanHelper
{
    private const string TabName = "毕设工具";
    private const string GroupName = "花园浇灌图纸";
    private const string ActionName = "BatchImportGardenDxf";

    [DeclareRegister]
    public void RegisterRibbon()
    {
        UnregisterRibbon();
        RibbonBar ribbonBar = new RibbonBar();
        var tab = ribbonBar.AddTab(TabName);
        if (tab == null)
        {
            tab = ribbonBar.Tabs.FirstOrDefault(t => t.Name == TabName);
        }
        if (tab != null)
        {
            var group = tab.AddCommandGroup(GroupName);
            group.AddCommand("批量导入6张DXF", ActionName);
        }
    }

    [DeclareUnregister]
    public void UnregisterRibbon()
    {
        RibbonBar ribbonBar = new RibbonBar();
        var tab = ribbonBar.Tabs.FirstOrDefault(t => t.Name == TabName);
        if (tab != null)
        {
            tab.Remove();
        }
    }

    [DeclareAction(ActionName)]
    public void BatchImportDxf()
    {
        string[] files = new string[]
        {
            "01_System_Topology.dxf",
            "02_Main_Power_Circuit.dxf",
            "03_PLC_DI_Wiring.dxf",
            "04_PLC_DO_Wiring.dxf",
            "05_PLC_AI_Wiring.dxf",
            "06_Cabinet_Layout.dxf"
        };

        string[] candidateDirs = new string[]
        {
            @"D:\Work\graduation-project\EPLAN电气图",
            @"E:\BS_Irrigation\EPLAN电气图",
            @"E:\AntigravityWorkspace\毕设_PLC组态王花园浇灌\EPLAN电气图"
        };

        string dxfDir = candidateDirs.FirstOrDefault(d => Directory.Exists(d) && File.Exists(Path.Combine(d, files[0])));
        if (string.IsNullOrEmpty(dxfDir))
        {
            using (FolderBrowserDialog dlg = new FolderBrowserDialog())
            {
                dlg.Description = "请选择包含 01~06 DXF 文件的【EPLAN电气图】文件夹：";
                if (dlg.ShowDialog() != DialogResult.OK)
                {
                    return;
                }
                dxfDir = dlg.SelectedPath;
            }
        }

        CommandLineInterpreter oCLI = new CommandLineInterpreter();
        int ok = 0;

        for (int i = 0; i < files.Length; i++)
        {
            string fullPath = Path.Combine(dxfDir, files[i]);
            if (!File.Exists(fullPath)) continue;

            string pageNo = (i + 1).ToString();
            // 依次尝试常见页全名格式（无结构前缀 / 斜杠页号 / GB_bas001 默认高层+位置结构）
            string[] pageCandidates = new string[]
            {
                pageNo,
                "/" + pageNo,
                "=CA1+A1/" + pageNo,
                "=1+1/" + pageNo
            };

            bool imported = false;
            foreach (string destPage in pageCandidates)
            {
                try
                {
                    ActionCallingContext impCtx = new ActionCallingContext();
                    impCtx.AddParameter("TYPE", "DXFDWGPAGE");
                    impCtx.AddParameter("FILENAME", fullPath);
                    impCtx.AddParameter("DESTINATIONPAGE", destPage);
                    if (oCLI.Execute("import", impCtx))
                    {
                        imported = true;
                        break;
                    }
                }
                catch
                {
                    // 尝试下一种页结构标识格式
                }
            }

            if (imported)
            {
                ok++;
            }
        }

        MessageBox.Show(
            "DXF 批量导入执行完毕：成功导入 " + ok + " / " + files.Length + " 页。\n\n" +
            "若成功页数为 0，请确认：\n" +
            "1) 已在页导航器中提前新建页号 1~6（多线原理图）；\n" +
            "2) 或直接按《09_硬件选型计算与EPLAN制图手册.md》路线 A：打开对应页 → 页 → 导入 → DXF/DWG（放置点 0,0）。",
            "花园浇灌 EPLAN 2024 辅助工具",
            MessageBoxButtons.OK,
            MessageBoxIcon.Information
        );
    }
}
