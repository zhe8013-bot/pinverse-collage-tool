# 拼个宇宙 · 本地图片拆层

从一张已合成的拼贴图里扣除旧照片，得到**原生尺寸的透明底图**和**可独立替换的白色照片槽**。能先找近方形照片候选，也能不依赖识别，直接手工画框。处理全程离线，不上传、不调用模型或 API，**没有背景补画、补纹或修复算法**。

## Windows 便携版

**[下载 64 位 Windows 版 .exe](https://github.com/zhe8013-bot/pinverse-collage-tool/releases/latest/download/Pinverse-Collage-Tool.exe)**。下载后双击打开，不用安装 Python、解压或运行终端命令。它不需要管理员权限；程序首次运行可能稍慢，因为会解包内置运行环境。发布页同时提供 SHA256 校验值。

## Windows 从源码运行

1. 安装 64 位 Python 3.11 或 3.12，保留安装程序的 Tcl/Tk 组件。建议勾选“Add Python to PATH”。
2. 解压此项目，双击 `start-windows.bat`。第一次会建立隔离环境，并在依赖缺失时安装 Pillow、NumPy、SciPy；安装需要联网，装好后运行可完全断网。如希望连安装也离线，可提前下载依赖 wheel，见下方。
3. 打开不透明的 JPEG、PNG 等图片。点击「识别方图候选」后人工检查位置，或直接按住左键拖框。右键点框删除，Ctrl+Z 撤销最后一个。拖框时要圈住整张照片，包括 JPEG 边缘可能混色的像素。框可接触但不可重叠；上限 64 个。
4. 点击「生成预览」。在「透明底图」中检查旧照片整个区域都是棋盘格（棋盘格只用于显示，不会写入图中）。在「白槽预览」中看换图后的排版。按需保存 PNG 图层 ZIP、OpenRaster（.ora）或单张 RGBA 透明底 PNG。

## macOS / Linux

安装带 Tcl/Tk 的 Python 3.11 或 3.12。部分 Linux 发行版需另装系统包 `python3-tk`。运行 `sh start-local.sh`，也可自己创建虚拟环境后执行：

```bash
python -m pip install -r requirements.txt
python app.py
```

如已有目标系统和 Python 版本对应的 wheel 文件，可用 `python -m pip install --no-index --find-links wheels -r requirements.txt` 离线安装。GUI 接受 96 像素起、最多 1200 万像素的不透明图片；使用 EXIF 矫正朝向后的像素坐标。

## 成品文件

| 文件 | 用途 |
| --- | --- |
| `background.png` | 不含已框选照片的透明底图。框外 RGB 逐像素不变，框内 RGBA 全为 0。 |
| `template.png` | 底图和纯白照片槽的合成预览，不包含旧照片。 |
| `mask.png`、`masks/` | 整体和逐槽灰度蒙版，白为照片位置。 |
| `layers/` | 各槽独立的 RGBA 白色 PNG；位置可查 `manifest.json`。 |
| `manifest.json` | 画布尺寸、槽位及图层坐标；bbox 为 [x, y, 宽, 高]，从左上角起算，z 小的在下。 |
| `.ora` | 可在 GIMP、Krita 等支持 OpenRaster 的软件中打开。不需要手动拼回图层。 |

换照片时，将新照片裁到对应蒙版、放到原白槽的位置，然后隐藏或移除白槽。导出文件不会嵌入原始文件或框内像素。**没被圈进框的内容会原样留在底图**，分享前务必看一眼底图；这不是通用隐私脱敏器。窗内的照片、照片上叠着的文字或画笔只按画框一起扣除，**不会**自动识别边界复杂的人像、提取贴纸文字或恢复被遮住的背景。自动方图候选可能多框或漏框，只是方便开始，始终以用户框选为准。

## 命令行与测试

画好框的坐标后，也可直接从终端运行（坐标为左上和右下，右下不含）：

```bash
python manual_core.py collage.jpg -o result --rect 30 50 330 350 --rect 400 80 700 380
python -m unittest discover -s tests -v
```

测试使用程序生成的图，不需要下载原样图。代码发布包不附私人图片或其指纹。
