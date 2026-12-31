# RegInsight 监管内化工作台 · 3.5.0

**[直接打开 RegInsight 在线工作台](https://master-z0719.github.io/reginsight-workbench/)**

使用新版 Edge 或 Chrome 打开即可体验，无需登录 GitHub 或下载安装包。首次加载需下载约 8 MB。

- 从 [监管内化任务](https://master-z0719.github.io/reginsight-workbench/#tasks) 进入，点击右上角的 **AI 助手** 或按 Alt + / 打开侧栏。可直接问“还有几个没完成的任务，最先办哪件？”，再追问“那第二件呢？”“它由谁负责？”。
- 在任意板块试问“今天我上传了什么资料”。内置示例单独统计。继续问“那内置示例有哪些？”“其中哪些是外规？”“它的第一条原文是什么？”，可以回到引用位置核对。这些查询不需要模型密钥。
- [监管处罚](https://master-z0719.github.io/reginsight-workbench/#penalty) 提供 172 宗虚构案件的 258 条模拟处罚明细。自有附件单独查看。

- 在 **[外规中心](https://master-z0719.github.io/reginsight-workbench/#external)** 打开虚构的云岛回执指引，查看四项监管重点和五维解读。进入 **[差异分析](https://master-z0719.github.io/reginsight-workbench/#gaps)** 打开示例批次，查看外规与内规的对照、差异和整改建议。示例为预先编写的虚构内容，浏览示例不调用模型。
- 需要自由讨论、写作或分析文件时，在「模型设置」填写自己的 DeepSeek API Key。浏览器直接连接 DeepSeek，模型调用可能计费。请只使用获准发送的脱敏材料。
- 在线体验版在当前标签页运行，不会读取其他设备或桌面工作台的资料和模型设置。**刷新或关闭页面后，临时资料和密钥会清空**，请及时导出结果。较长的分析任务会顺序执行，请保持网页打开。
- 证明截图留在浏览器内。若浏览器不支持文字识别，可对照原图粘贴或输入文字，确认后再验证。

[网页版构建与验证说明](pages/README.md) · 在线版和 Codespaces 源码均为 3.5.0。

## Windows 免安装版（历史版本 2.8.6）

**[下载 RegInsight 2.8.6 · Windows x64 压缩包](https://github.com/Master-Z0719/reginsight-workbench/raw/refs/heads/main/RegInsight-2.8.6-Windows-x64.zip)**

1. 点击上方链接下载安装包，在 Windows 10 或 11 上完整解压，双击 **启动工作台.cmd**，浏览器会自动打开。使用期间保持启动窗口打开。
2. 点击右上角 **模型设置**，输入自己的 DeepSeek API Key 和可用模型名称，点击 **保存设置**。再次打开设置，可以测试连接。
3. 可先导入「虚构示例」里的外规和内规，体验从解读到差异分析的流程。仅使用获准发送给 DeepSeek 的材料，模型调用可能计费。

免安装版内置 Python 运行环境，在本机独立运行，无需开通 Codespaces。资料保存在当前 Windows 用户目录，密钥仅保留在运行中的工作台服务内存中，关闭启动窗口即可结束服务。

<details>
<summary>压缩包 SHA-256</summary>

`44edafe9d7cb2eb556913f71f8c833141d55aed506b0c2897d658b135c538b2e`

</details>

## 在 GitHub Codespaces 运行（可选，需账号有可用额度）

1. 登录 GitHub，前往 [你的 Codespaces](https://github.com/codespaces)。如果已有本仓库的环境，直接打开它。第一次使用时，在仓库的 **Code → Codespaces** 中创建自己的环境。
2. 等待启动脚本完成。在编辑器下方的 **Ports / 端口** 找到 **8786 · RegInsight**，保持 **Private / 私有**，点击地球图标在新浏览器标签页中打开。请勿将端口设成公开。
3. 打开右上角 **模型设置**，填入自己的 DeepSeek API Key 和账号可用的模型名称，点击 **保存设置**。再次进入可选择 **测试当前连接**。测试会请求模型，可能计费。
4. 在外规中心导入一份获准使用的外规，在内部制度中心上传对应内规。外规解读完成后，在差异分析中选取两者进行匹配。

### Codespaces 资料、权限和费用

- 公开仓库提供源代码和免安装包。使用云端功能时，每位使用者需登录自己的 GitHub 账号，创建独立 Codespace，保持端口私有并使用自己的模型密钥。请勿把密钥或业务资料提交到仓库。
- 密钥从浏览器发至当前 Codespace 的工作台进程。保存设置后，使用同一工作区的其他已登录设备也能调用它。关闭标签页不会清除密钥。使用 **清除设置** 或停止环境可结束本次配置。重启后需要重新填写。
- 文件会传到云端。导入外规可能自动触发 AI 解读，模型调用会把相关内容发送到 DeepSeek。仅使用允许上传和调用外部模型的资料。
- 资料库及其加密密钥保存在容器用户目录 `~/.local/share/reginsight/`，与仓库分开。能控制该容器的人员也能访问其数据。停止后再启动同一环境可以继续工作。重建、删除或过期回收环境可能丢失资料，请提前下载所需原件和结果。
- 用完到 [Codespaces 列表](https://github.com/codespaces) 选择 **… → Stop codespace**。停止后保留的环境仍占用存储额度。详见 [端口可见性](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace) 和 [费用说明](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces)。

### Codespaces 启动维护

每次启动由 `.devcontainer/start.sh` 安装依赖并启动回环服务。如果在页面里停止了工作台，可在同一环境的仓库根目录运行 `bash .devcontainer/start.sh`。日志位于 `~/.local/share/reginsight/server.log`。
