# 拼个宇宙 · 离线拼贴拆层

把已经压平的拼贴图整理成**可换照片的模板**。工具在本地找出照片位和贴纸候选，由你核对、增删选区，再导出透明底图、白色照片槽和独立贴纸。安装依赖后可断网使用，不上传图片、不调用云端模型，也不会补画被遮挡的内容。

## 下载与版本

| 版本 | 使用方式 | 适合 |
| --- | --- | --- |
| [Windows 64 位便携版 v0.1.0](https://github.com/zhe8013-bot/pinverse-collage-tool/releases/tag/v0.1.0) | 在发布页下载 `Pinverse-Collage-Tool.exe`，双击运行，不用装 Python。 | 试用基础框选、预览和导出。 |
| [当前源码版](https://github.com/zhe8013-bot/pinverse-collage-tool/tree/main) | 按下方步骤启动，提供照片位和贴纸候选及手动修正。 | 想预览、复核并调整选区，或复用导出代码。 |

**项目状态：离线原型，需人工复核。** 本轮自动识别实验已暂停，未合入当前版本，也没有发布新的 Windows 包。已有便携版通过了构建机启动和样例导出验证，不代表可对任意拼贴图自动完成整图拆层。

## 从源码运行

- **Windows**：安装带 Tcl/Tk 的 64 位 Python 3.11 或 3.12，解压源码后双击 `start-windows.bat`。
- **macOS / Linux**：安装带 Tcl/Tk 的 Python 3.11 或 3.12，再运行 `sh start-local.sh`。部分 Linux 发行版还需安装 `python3-tk`。

第一次安装 Pillow、NumPy 和 SciPy 通常需要联网，装好后可断网运行。若已准备好对应系统和 Python 版本的 wheel，可用 `python -m pip install --no-index --find-links wheels -r requirements.txt` 离线安装。也可在自己的 Python 虚拟环境中安装 `requirements.txt` 后运行 `python app.py`。

## 怎么拆、怎么换图

1. 打开不透明的 JPEG、PNG 等图片。短边至少 96 像素，总像素不超过 1,200 万；坐标以 EXIF 朝向矫正后的图片为准。
2. 先点「找整张照片」，再点「找贴纸轮廓」。漏掉的照片可以拖框补选，实色贴纸可以手绘轮廓；右键删除错误候选，Ctrl+Z 撤销。白框通常按内孔找照片位，外框尽量保留在底图。
3. 点「生成预览」，切换「透明底图」和「白槽预览」，检查旧照片有没有残留，贴纸或相框有没有被一起扣走。棋盘格、候选轮廓和编号都不会写入导出。
4. 导出后，把新照片放到相应白槽的位置，用该槽的蒙版裁切，再隐藏或移除白槽。如果移动贴纸或换图时露出不该出现的空白，回去修正选区再导出。

## 导出文件

| 文件 | 内容 |
| --- | --- |
| `background.png` | 按选区扣除后的透明底图。未选中的区域保留原像素，不会被重绘。 |
| `template.png` | 底图、白色照片槽和贴纸合成的预览。 |
| `mask.png`、`masks/` | 整体照片蒙版和每个照片槽的独立蒙版。 |
| `layers/`、`manifest.json` | 独立 PNG 与图层坐标。坐标为 `[x, y, 宽, 高]`，`z` 越小越靠下。 |
| PNG 图层 ZIP、`.ora` | 可选的两种打包方式。ORA 可在支持 OpenRaster 的软件中打开，例如 GIMP 或 Krita；本仓库不直接导出 PSD。 |

## 使用限制

- 这不是原始图层恢复工具。只能从压平图里分离可见内容；被挡住的相框、文字、贴纸和底图不会自动补齐。文字若被选为贴纸，导出的是像素图，不是可编辑字体。
- 重叠、异形照片位或浅色贴纸容易漏选、误选。半透明边缘可能带原底色。**漏选内容会留在底图**，不适合把导出当作照片脱敏结果直接分享。

## 命令行与复用

```bash
python manual_core.py collage.jpg -o result --rect 30 50 330 350 --rect 400 80 700 380
python -m unittest discover -s tests -v
```

命令行框选使用左上、右下坐标，不含右下边界。测试使用程序生成的图片，不需要下载私人样图。

- `photo_detect.photo_candidates(image)`：返回照片位候选、轮廓与位置。候选分数不是准确率。
- `sticker_detect.propose_stickers(image, photo_boxes)`：基于已核对的照片位提出贴纸蒙版。
- `manual_core.extract(image, out, boxes, stickers=reviewed, allow_overlap=True)`：按确认后的选区导出，不修补图片。
