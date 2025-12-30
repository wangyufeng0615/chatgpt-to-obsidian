# ChatGPT to Obsidian Migrator

将 ChatGPT 导出的对话数据迁移到 Obsidian，支持增量导入。

## 使用方法

在 Claude Code 中直接说：

```
把我的 ChatGPT 导出数据 ~/Downloads/chatgpt-export 导入到 Obsidian ~/Documents/Obsidian/chatgpt
```

Claude 会自动调用此 skill 完成迁移。

### 手动执行

```bash
python ~/.claude/skills/chatgpt-to-obsidian/migrate.py <源目录> <目标目录> [--force]
```

- `--force`：强制重新导入所有对话，忽略已存在的文件

## 如何导出 ChatGPT 数据

1. 打开 ChatGPT 网页版
2. 点击右上角头像 → **设置**
3. 选择 **数据控制** (Data controls)
4. 点击 **导出数据** (Export data)
5. 确认后等待邮件通知（通常几分钟内）
6. 从邮件中下载 ZIP 文件并解压
7. 将解压后的文件夹路径交给此 skill 处理

## 支持的内容类型

- 文本消息、代码块
- 图片（上传的图片、DALL-E 生成）
- 语音消息（WAV 音频文件）
- AI 思考过程（o1/o3 模型）
- 代码执行结果
- 网页浏览结果
- 自定义指令
- 群聊

## 增量导入

默认只处理新增或更新的对话。每个 Markdown 文件的 frontmatter 中包含 `conversation_id`，用于追踪变更。
