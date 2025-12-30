# SKILL: ChatGPT to Obsidian Migrator

将 ChatGPT 导出的全量对话数据迁移到 Obsidian，支持增量导入。

相比让AI从头探索导出数据的结构，此SKILL预计能节省一定时间，它会将导出数据中的各类内容都迁移到 Obsidian 中。

## 安装

如果是`claude code`:

```bash
git clone https://github.com/yourname/chatgpt-to-obsidian.git ~/.claude/skills/chatgpt-to-obsidian
```

或手动下载后放入 `~/.claude/skills/` 目录。

如果是其他AI工具：放入其指定的skills目录即可，甚至也可以不放到skills，而是让AI直接读取此目录中的内容。

## 使用方法

在 Claude Code 中直接说：

```
把我的 ChatGPT 导出数据 ~/Downloads/chatgpt-export 导入到 Obsidian ~/Documents/Obsidian/chatgpt
```

Claude 会自动调用此 skill 完成迁移。

### 手动执行(一般不需要)

```bash
python ~/.claude/skills/chatgpt-to-obsidian/migrate.py <源目录> <目标目录> [--force]
```

- `--force`：强制重新导入所有对话，忽略已存在的文件

## 如何导出 ChatGPT 数据

1. 打开 ChatGPT 网页版
2. 点击头像 → **设置**
3. 选择 **数据管理** (Data controls)
4. 点击 **导出数据** (Export data)
5. 确认后等待邮件通知（通常几分钟内）
6. 从邮件中下载 ZIP 文件并解压
7. 将解压后的文件夹路径交给 AI 处理

## 支持的内容类型

- 文本消息、代码块
- 图片（上传的图片、DALL-E 生成）
- 语音消息（WAV 音频文件）
- AI 思考过程（o1/o3 模型）
- 代码执行结果
- 网页浏览结果
- 自定义指令
- 群聊

## 关于增量导入

默认只处理新增或更新的对话。每个 Markdown 文件的 frontmatter 中包含 `conversation_id`，用于追踪变更。

## LICENCE

MIT