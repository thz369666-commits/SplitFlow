# SplitFlow

**[下载 Windows 64 位版 · Download for Windows](https://github.com/thz369666-commits/SplitFlow/releases/latest/download/SplitFlow-win64.zip)**

SplitFlow 是一款离线 PDF 拆分工具。如果网站要求每个附件不超过 2 MB，选择 **Adaptive greedy**，把上限设为 **2 MB**，再点击 **Split PDF**。程序会按原顺序保留所有页面，并显示每个文件的实际大小。整个过程在本机完成，PDF 不会上传到服务器。

如果某一页单独保存后仍然超限，程序会保留该页并标记 **OVER LIMIT**。这时可以先压缩该页，或调高上限后重试。

SplitFlow splits a PDF into smaller files on Windows. It works offline and keeps pages in their original order. Use **Adaptive greedy** when an upload form limits the size of each attachment.

## Windows 下载与运行 · Windows download

1. Download **SplitFlow-win64.zip** from [Releases](https://github.com/thz369666-commits/SplitFlow/releases/latest).
2. Extract the entire ZIP. Keep the `_internal` folder beside `SplitFlow.exe`.
3. Open **SplitFlow.exe**. The portable build includes Python and its dependencies.

下载后请完整解压，再运行文件夹里的 **SplitFlow.exe**。请保留同目录下的 `_internal` 文件夹。

## Choose a split method

| Method | Setting | How it works |
| --- | --- | --- |
| **Adaptive greedy** | Maximum file size | Measures each candidate PDF in memory and saves the last version that fits. |
| **Fixed-page** | Pages per file | Starts a new file after the chosen number of pages. File sizes vary. |
| **Average-size estimate** | Target file size | Estimates a page count using the original file's average bytes per page. Individual files may exceed the target. |

For a 2 MB attachment limit, select **Adaptive greedy**, enter **2 MB**, choose an output folder and click **Split PDF**. The results show page ranges, actual sizes and the page integrity check. SplitFlow uses 1 MB = 1,024 KB.

If a single page exceeds the limit, SplitFlow writes it separately and flags the run as unsuccessful. Increase the limit or reduce that page's size before retrying.

The **Algorithm comparison** tab evaluates all three methods against one size limit. You can export results as CSV and charts as PNG.

## Run from source

Install Python 3.10 or later with the Windows Python launcher. Run these scripts from the project directory. The first step downloads dependencies into a local virtual environment.

```bat
setup_env.bat
run_app.bat
```

Run `run_tests.bat` to test the splitting core. The tests generate their own PDFs.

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
