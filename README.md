# 拼个宇宙 · 本地图片拆层

对拼贴图分别提出**整张照片位**和**贴纸轮廓**候选，得到原生尺寸透明底图、可独立替换的白色照片位和透明贴纸。贴纸在原图上只显示贴边线及编号，线和编号不会写进导出。运行离线，不调用模型、不上传图像、**不补画遮挡内容**。

## Windows

1. 安装 64 位 Python 3.11 或 3.12，保留安装程序的 Tcl/Tk 组件。建议勾选“Add Python to PATH”。
2. 解压此项目，双击 `start-windows.bat`。第一次会建立隔离环境，并在依赖缺失时安装 Pillow、NumPy、SciPy；安装需要联网，装好后运行可完全断网。如希望连安装也离线，可提前下载依赖 wheel，见下方。
3. 打开不透明的 JPEG、PNG 等图片。先点「找整张照片」，核对后再点「找贴纸轮廓」。左键可拖框补照片；「手绘贴纸轮廓」适合补选实色贴纸，右键可删除不需要的候选，Ctrl+Z 撤销修改。白框照片优先识别内孔，外框尽量留在底图；照片位可叠放，后画的位于上方。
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
| `background.png` | 不含已框选照片的透明底图。照片与贴纸选区之外 RGB 逐像素不变；移除区域的 RGBA 全为 0。 |
| `template.png` | 底图、纯白照片槽和选中的贴纸的合成预览。 |
| `mask.png`、`masks/` | 整体和逐槽灰度蒙版，白为照片位置。 |
| `layers/` | 各槽独立的 RGBA 白色 PNG，以及贴纸的独立 PNG；位置可查 `manifest.json`。 |
| `manifest.json` | 画布尺寸、槽位及图层坐标；bbox 为 [x, y, 宽, 高]，从左上角起算，z 小的在下。 |
| `.ora` | 可在 GIMP、Krita 等支持 OpenRaster 的软件中打开。不需要手动拼回图层。 |

换照片时，将新照片裁到对应蒙版、放到原白槽的位置，然后隐藏或移除白槽。导出不嵌入原始整图；选中的贴纸层是从合成图扣出的可见颜色，半透明边缘可能带底色，需先核对。**没被圈进框的内容会原样留在底图**，分享前务必看一眼底图；这不是通用隐私脱敏器。照片框内未选为贴纸的内容会随照片透明化。贴纸识别是可删除的候选，不是 OCR，不将贴纸文字变成可编辑字体，也不会恢复被遮住的背景。自动候选可能漏标或误标，始终以用户核对后的选区为准。

## 命令行与测试

画好框的坐标后，也可直接从终端运行（坐标为左上和右下，右下不含）：

```bash
python manual_core.py collage.jpg -o result --rect 30 50 330 350 --rect 400 80 700 380
python -m unittest discover -s tests -v
```

测试使用程序生成的图，不需要下载原样图。代码发布包不附私人图片或其指纹。


## 作为离线引擎复用

- `photo_detect.photo_candidates(image)`：照片位候选。每项携带原生像素位置 `bbox=[x,y,w,h]`、轮廓点和排序分数。分数不是准确率。
- `sticker_detect.propose_stickers(image,photo_boxes)`：独立贴纸候选，每项返回裁切后的 8 位透明度蒙版和原生坐标。最好先核对照片位再调用。可以保留或删除候选，识别不到的实色装饰可人工圈选。
- `manual_core.extract(image, out, boxes, stickers=reviewed, allow_overlap=True)`：从确认的选区导出。它不做图片修补。整张图、贴纸概念和作者原始层无法仅凭一张压平图唯一确定，弯曲照片条、大面积遮挡、浅色底上的彩色贴纸应人工复核。框选参数是左上、右下半开像素坐标。
