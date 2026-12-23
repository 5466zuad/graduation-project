// =====================================================================
//  EPLAN Electric P8 2024 辅助菜单脚本：一键批量导入 6 张 DXF 图纸
//  加载方法：打开 EPLAN 2024 → 扩展程序(或工具) → 脚本 → 加载 → 选中本文件
//  加载后，顶部菜单栏会出现【毕设工具】→【批量导入花园浇灌6张DXF】
// =====================================================================

using System.IO;
using System.Windows.Forms;
using Eplan.EplApi.ApplicationFramework;
using Eplan.EplApi.Gui;
using Eplan.EplApi.Scripting;

public class GardenIrrigationEplanHelper
{
    private const string DefaultDxfDir = @"E:\AntigravityWorkspace\毕设_PLC组态王花园浇灌\EPLAN电气图";

    [DeclareMenu]
    public void CreateMenu()
    {
        Eplan.EplApi.Gui.Menu oMenu = new Eplan.EplApi.Gui.Menu();
        uint menuId = oMenu.AddMainMenu("毕设工具", "帮助", "一键批量导入6张花园浇灌DXF", "BatchImportGardenDxf", "批量导入全套6张花园浇灌A3电气原理图DXF", 1);
    }

    [DeclareAction("BatchImportGardenDxf")]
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

        string dxfDir = DefaultDxfDir;
        if (!Directory.Exists(dxfDir))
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

            string pageName = "=" + (i + 1).ToString();
            // 先新建一页空白多线原理图 (页号 1..6)
            ActionCallingContext pageCtx = new ActionCallingContext();
            pageCtx.AddParameter("PAGENAME", (i + 1).ToString());
            pageCtx.AddParameter("PAGETYPE", "1");
            oCLI.Execute("XGedCreatePageAction", pageCtx);

            // EPLAN P8 标准 DXF 页面导入参数 TYPE=DXFDWGPAGE
            ActionCallingContext impCtx = new ActionCallingContext();
            impCtx.AddParameter("TYPE", "DXFDWGPAGE");
            impCtx.AddParameter("FILENAME", fullPath);
            impCtx.AddParameter("DESTINATIONPAGE", (i + 1).ToString());
            if (oCLI.Execute("import", impCtx))
            {
                ok++;
            }
        }

        MessageBox.Show(
            "脚本执行完成！已处理 " + ok + " 张图纸。\n如个别页因项目结构未打开而跳过，请先打开基于 GB_bas001.zw9 创建的项目，或按《09_硬件选型计算与EPLAN制图手册.md》执行菜单导入。",
            "花园浇灌毕设辅助工具",
            MessageBoxButtons.OK,
            MessageBoxIcon.Information
        );
    }
}
