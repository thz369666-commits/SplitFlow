<h1 align="center">SplitFlow</h1>

<p align="center">
  <strong>Split PDFs offline by file size or page range on Windows.</strong><br>
  按文件大小或页码拆分 PDF，文档始终留在你的电脑上。
</p>

<p align="center">
  <a href="https://github.com/thz369666-commits/SplitFlow/releases/download/v2.0.0/SplitFlow-Setup-2.0.0.exe"><img src="docs/setup.svg" width="200" alt="Windows Installer (.exe) · 下载安装版"></a>
  <a href="https://github.com/thz369666-commits/SplitFlow/releases/download/v2.0.0/SplitFlow-win64.zip"><img src="docs/portable.svg" width="200" alt="Portable ZIP · 下载便携版"></a>
</p>

<p align="center">
  Windows 64-bit · v2.0.0 · No Python required ·
  <a href="#简体中文">简体中文</a> ·
  <a href="https://github.com/thz369666-commits/SplitFlow/releases">Releases / 所有版本</a>
</p>

![Preview page ranges and split a 12-page report into three PDFs](docs/splitflow-en.gif)

<p align="center"><em>Custom split · Save pages 1–4, 5–8 and 9–12 as three separate PDFs.</em></p>

## English

Download the [Windows installer](https://github.com/thz369666-commits/SplitFlow/releases/download/v2.0.0/SplitFlow-Setup-2.0.0.exe) or [portable ZIP](https://github.com/thz369666-commits/SplitFlow/releases/download/v2.0.0/SplitFlow-win64.zip). For the portable build, extract the entire archive and keep `_internal` beside `SplitFlow.exe`. Both builds include Python.

The app starts in Simplified Chinese. Select **English** in the upper-right corner. SplitFlow remembers your choice.

**For a 2 MB attachment limit**, open the PDF, choose **Auto split → Split by size (measured)**, enter **2 MB** and click **Split PDF**. Check the results table for actual sizes and page verification. A single page over the limit is saved separately and flagged. Compress that page or raise the limit before retrying. SplitFlow uses 1 MB = 1,024 KB.

**For specific chapters**, choose **Custom split** and enter one inclusive range per file. Click **Add output file** for each additional range. The preview follows your edits and the size updates before you save. Ranges can overlap or skip pages. SplitFlow numbers the output files and preserves existing files.

**For equal page counts**, use **Fixed-page**. The last file may be shorter. **Average-size estimate** uses the average bytes per page and may exceed your target. Use **Algorithm comparison** to compare all three methods under one limit and export CSV data or PNG charts.

## Run from source

Install Python 3.10 or later with the Windows Python launcher. Run these scripts from the project directory. The first step downloads dependencies into a local virtual environment.

```bat
setup_env.bat
run_app.bat
```

Run `run_tests.bat` to test the splitting core and bilingual interface. The tests generate their own PDFs.

### Command line

After setup, open Command Prompt in the project directory and replace `input.pdf` with your file path.

```bat
set "PYTHONPATH=src"
.venv\Scripts\python.exe -m pdfsplit.cli split input.pdf --limit 2MB --out parts
.venv\Scripts\python.exe -m pdfsplit.cli compare input.pdf --limit 2MB --fixed-pages 10 --out comparison
```

### Build the portable Windows app

```bat
.venv\Scripts\python.exe -m pip install pyinstaller
packaging\build_exe.bat
```

The build writes `dist\SplitFlow-win64.zip`.

## 简体中文

![在自定义拆分中输入页码，预览对应页面和文件大小，再将 12 页报告导出为 3 份 PDF](docs/splitflow.gif)

<p align="center"><em>自定义拆分演示 · 第 1–4 页、第 5–8 页、第 9–12 页各存为一份 PDF</em></p>

### 第一次使用

**安装版**下载后运行安装程序。**便携版**请完整解压 ZIP，保留同目录下的 `_internal` 文件夹，双击 `SplitFlow.exe`。

### 网站限制每个附件最多 2 MB？

1. 点击 **选择 PDF 文件**，打开原文档。
2. 在 **自动拆分** 中选择 **按大小拆分（逐页实测）**，把上限设为 **2 MB**。
3. 确认输出文件夹，点击 **拆分 PDF**。完成后，在结果表里检查每份的实际大小和校验结果。

> 如果单独一页就超过上限，SplitFlow 会保留这一页并标记 **超限**。请先压缩该页或提高上限。进度达到 100% 只代表处理结束。

### 想按章节拆分，或让两份文件共用几页？

切换到 **自定义拆分**。每行对应一份 PDF，起止页都包含在内。输入页码时，右侧会跳转到对应页面，左侧会显示该范围的文件大小。将鼠标悬停在大小上可查看精确字节数。

例如，把第一份设为 **1–5**，点击 **增加拆分文件**，再把第二份设为 **3–8**。这样第 3–5 页会同时出现在两份文件里。未选中的页面不会导出，重复的页面会分别计入进度和校验。

默认情况下，程序会新建文件夹，依次保存为 `讲义-part01.pdf`、`讲义-part02.pdf` 等。遇到重名文件或文件夹会自动追加编号。点击 **打开输出文件夹** 即可查看结果。

### 如何选择自动拆分方式？

| 需求 | 选择 | 注意事项 |
| --- | --- | --- |
| 附件有大小上限 | 按大小拆分（逐页实测） | 按原顺序逐页测量，单页超限会单独标记 |
| 每 10 页一份 | 固定页数 | 最后一份可能不足 10 页，文件大小不限 |
| 按平均大小粗略分组 | 平均大小估算 | 根据平均每页大小推算页数，个别文件可能超限 |

在 **算法对比** 中设置统一上限，点击 **开始对比**，即可导出 CSV 数据和 PNG 图表。导出内容跟随界面语言，需要英文字段时请先切换到 English。
