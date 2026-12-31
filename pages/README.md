# 构建在线体验版

网页运行在独立的浏览器 Worker 中。每个标签页会创建独立的临时工作区。关闭或刷新页面，临时工作区和模型设置都会清空。只有选择需要模型的操作才会使用填写的密钥访问 DeepSeek 官方接口。

## 本地构建

从项目根目录执行以下命令。需要 Python 3.11 或更高版本、Node.js 22 或更高版本，以及包含 Pyodide 和 PDF.js 固定资源的 `gh-pages` 分支。

```sh
git worktree add --detach ../reginsight-pages origin/gh-pages
python -m pip install -r requirements.txt
python -B pages/build.py --site ../reginsight-pages
node pages/test.cjs ../reginsight-pages
```

脚本只从工作台源码、文档模板和指定版本的 pypdf 构建应用包，并在临时目录重新生成模拟处罚数据。它不会复制现有工作区。应用包、Worker 和页面资源按内容版本加载。发布前核对 `gh-pages` 工作目录的变更，只提交网页产物。

测试会解压网站使用的运行时并在 WebAssembly 中启动工作台，核对演示数据、资料导入和导出、按上传来源统计、引用、跨轮指代和模型连接限制。模型返回由内存中的测试替身提供，无需密钥。可在应用源码目录另行运行 Python 和前端测试。

```sh
python -B -m unittest discover -s workbench/tests -t .
node --test workbench/tests/*.cjs
```

在线版仅使用临时内存文件系统。Codespaces 通过私有端口运行，使用独立的加密存储实现。`session_backend.py` 仅能在浏览器运行时加载。
