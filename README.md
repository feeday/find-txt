# FindTXT

Windows x64 离线大文本搜索与目录清单提取工具，使用 Python Tkinter + ripgrep。单文件 FindTXT.exe 内置搜索引擎和 Python 运行时，不需要额外安装 Python。

## TXT 搜索

1. 打开 [Actions](https://github.com/feeday/find-txt/actions)，选择成功的 Build Windows EXE，下载 FindTXT-Windows-x64，解压得到 FindTXT.exe。
2. 将自己的 find.txt 放在 EXE 同目录；界面默认读取 find.txt，也可点击「选择 TXT」读取任意文件。数据文件始终外置，不会打包或上传。
3. 双击运行；输入多个空格分隔的关键词（AND，不限顺序），或选择完整短语、正则表达式模式。正则也可使用 r: 前缀。

查询示例：`report`、`report 2025`（同时包含两个词）、`r:report.*2025`（正则）。界面顶部提供项目源码链接，搜索引擎栏提供 [ripgrep 官方下载地址](https://github.com/BurntSushi/ripgrep/releases) 及 Windows x64 直链。EXE 默认使用内置引擎，下载仅用于需要更换引擎时。

保留真实分块进度、扫描速度、匹配行数、预计剩余时间、停止、复制、导出及编码选择。预览最多 2000 条，导出包含所有已匹配行。原始清单只读。

## 目录提取

点击主界面顶部的「目录提取」，可输入或选择本地目录，也支持直接粘贴 UNC 网络共享路径，例如：

```text
D:\Datas\Voxceleb
\\TNAS-71A3\Datas\开源数据集\多模态\鉴伪\Voxceleb
```

程序会递归遍历该目录及所有子目录，将每个文件的完整路径写入 TXT，每行一条。输出位置可自行选择；支持停止，停止后保留已写入的部分结果。

提取窗口实时显示已提取文件数、已遍历目录数、扫描速度、耗时和跳过的访问错误数。采用单次遍历，不预先扫描总量，避免 NAS 目录被重复读取。包含隐藏文件；跳过符号链接、目录联接点等重解析点，避免循环扫描。输出为 UTF-8 BOM，原始文件不会被修改。

## 本地构建

在 Windows x64 安装 Python 3.12 后，在仓库目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

脚本从 ripgrep 官方 16.0.0 release 下载并校验 SHA256，然后使用 PyInstaller 打包，运行内置搜索及目录提取自检。输出 dist/FindTXT.exe。

第三方组件 ripgrep 采用 MIT 或 Unlicense；对应许可证文件包含在 EXE 的 licenses/ripgrep 资源目录内。源码及本地 TXT 不需要随 EXE 分发。
