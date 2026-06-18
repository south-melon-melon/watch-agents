# 打包为 EXE 可执行文件

## 方案概述

基于以下决策打包：

- **单文件**（`--onefile`）：方便分发，启动时自解压（约 1-3 秒）
- **干净 venv**：确保只打包真正需要的依赖，体积最小
- **UPX 压缩**：对 EXE 再压缩约 30-50%
- **`.spec` 文件**：集中管理排除项，方便重复打包
- **`sys.frozen` 路径修复**：`config/floating.json` 始终写到 EXE 旁边（已修复）

## 前置准备

### 1. 安装 UPX

从 https://upx.github.io 下载 Windows 版，解压后将 `upx.exe` 所在目录加入系统 PATH，
或记下路径备用（打包时通过 `--upx-dir` 指定）。

验证：

```powershell
upx --version
```

### 2. 创建干净的打包专用 venv

```powershell
# 在项目根目录执行
python -m venv build-venv
build-venv\Scripts\activate

# 只装必要依赖
pip install colorama pyinstaller
```

> 不要在全局环境或开发环境里打包，否则会把无关包牵连进去。

## 第一步：打基线版本

先不排除任何模块，确认程序能正常运行，记录体积。

```powershell
pyinstaller --onefile --console --name watch_agents --add-data "src;src" watch_agents.py
```

打包完成后：

```powershell
# 查看基线体积
(Get-Item dist\watch_agents.exe).Length / 1MB
```

运行测试（加 `--mock` 避免依赖真实环境）：

```powershell
dist\watch_agents.exe --mock --max-seconds 5
```

## 第二步：生成并编辑 .spec 文件

第一步会生成 `watch_agents.spec`，编辑它，添加排除项和 UPX 配置。

将 `watch_agents.spec` 中的 `Analysis(...)` 调用改为：

```python
a = Analysis(
    ['watch_agents.py'],
    pathex=[],
    binaries=[],
    datas=[('src', 'src')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 测试与调试
        'unittest', 'doctest', 'pdb', 'pydoc',
        # 网络与协议（项目不使用）
        'email', 'html', 'http', 'xml', 'xmlrpc',
        # 已废弃或打包工具
        'setuptools', 'pip',
        # 其他用不到的标准库
        'turtle', 'turtledemo', 'tkinter.test', 'test',
    ],
    noarchive=False,
    optimize=0,
)
```

同时找到 `EXE(...)` 调用，确认 `upx=True`（默认就是 True，如需指定路径加 `upx_dir='C:/path/to/upx'`）：

```python
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='watch_agents',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,                        # 启用 UPX 压缩
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
```

## 第三步：用 .spec 打包优化版

```powershell
pyinstaller watch_agents.spec
```

对比体积：

```powershell
(Get-Item dist\watch_agents.exe).Length / 1MB
```

再次验证运行正常：

```powershell
dist\watch_agents.exe --mock --max-seconds 5
```

## 分发

将 `dist\watch_agents.exe` 单文件发给对方即可。首次运行后会在 EXE 同目录自动创建 `config\floating.json`。

## 清理构建产物

```powershell
Remove-Item -Recurse -Force build
# dist\ 保留（含 EXE）
# watch_agents.spec 保留（下次重复打包用）
```

## 常见问题

### 打开后闪退

用 `--console` 模式运行，查看具体报错。

### 提示找不到模块

在 `.spec` 的 `hiddenimports` 里加入该模块名，例如：

```python
hiddenimports=['colorama'],
```

### 杀毒软件误报

单文件 EXE 偶有误报（UPX 会略微加重）。如遇问题，改用 `--onedir`：将 `watch_agents.spec` 里的
`EXE(a.scripts, a.binaries, a.datas, ...)` 拆回 `COLLECT()`，生成文件夹打包成 zip 分发。

### config/ 路径问题

已在 `src/main.py` 中修复（`sys.frozen` 判断）。打包后配置文件存于 EXE 同目录的 `config\floating.json`，
不会因 EXE 移动而丢失。
