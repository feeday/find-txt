# FindTXT

Windows x64 离线大文本搜索工具，使用 Python Tkinter + ripgrep。单文件 FindTXT.exe 内置搜索引擎和 Python 运行时，不需要额外安装 Python。

## 使用

1. 打开 [Actions](https://github.com/feeday/find-txt/actions)，选择成功的 Build Windows EXE，下载 FindTXT-Windows-x64，解压得到 FindTXT.exe。
2. 将自己的 find.txt 放在 EXE 同目录；或在界面浏览选择其他 TXT。数据文件始终外置，不会打包或上传。
3. 双击运行；输入多个空格分隔的关键词（AND，不限顺序），或选择完整短语、正则表达式模式。正则也可使用 r: 前缀。

保留真实分块进度、扫描速度、匹配行数、预计剩余时间、停止、复制、导出及编码选择。预览最多 2000 条，导出包含所有已匹配行。原始清单只读。

## 本地构建

在 Windows x64 安装 Python 3.12 后，在仓库目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

脚本从 ripgrep 官方 16.0.0 release 下载并校验 SHA256，然后使用 PyInstaller 打包，运行内置搜索自检。输出 dist/FindTXT.exe。

第三方组件 ripgrep 采用 MIT 或 Unlicense；对应许可证文件包含在 EXE 的 licenses/ripgrep 资源目录内。源码及本地 TXT 不需要随 EXE 分发。
