---
name: chatgpt-to-obsidian
description: Migrate ChatGPT exports to Obsidian markdown. Supports incremental import, images, voice, DALL-E, and all content types.
dependencies: python>=3.8
---

# ChatGPT to Obsidian Migrator

## When to Use

Invoke this skill when the user:
- Wants to migrate/import ChatGPT conversations to Obsidian
- Has exported ChatGPT data and wants to convert it to markdown
- Asks about syncing ChatGPT history with Obsidian vault

## Required Inputs

1. **Source directory**: Path to extracted ChatGPT export (must contain `conversations.json`)
2. **Output directory**: Path to Obsidian vault folder

## Usage

Run the migration script:

```bash
python ~/.claude/skills/chatgpt-to-obsidian/migrate.py <source_dir> <output_dir> [--force]
```

Options:
- `--force`: Re-import all conversations, ignoring existing files

## Incremental Import

By default, only new or updated conversations are processed. Each markdown file stores a `conversation_id` in frontmatter to track changes across imports.

## Output Format

Each conversation becomes a markdown file with:
- YAML frontmatter (title, source, conversation_id, created, updated, tags)
- `## User` and `## Assistant` message sections
- Voice messages marked as `## User (Voice)`
- Embedded attachments: `![[attachments/filename.ext]]`

## Content Type Coverage

| Type | Format |
|------|--------|
| Text, Code | Markdown / fenced blocks |
| Images, DALL-E | Embedded with `![[]]` |
| Voice messages | WAV files embedded |
| AI thoughts (o1/o3) | `[!note]-` callout |
| Reasoning recap | `[!summary]-` callout |
| Code execution | Fenced code blocks |
| Web browsing | `[!quote]` callout |
| Custom instructions | `[!info]-` callout |
| System errors | `[!warning]` callout |

## Example

```
User: Import my ChatGPT export from ~/Downloads/chatgpt-export to my Obsidian vault

Claude: [Runs migrate.py]

=== Migration Complete ===
New conversations: 1760
Updated conversations: 0
Unchanged (skipped): 0
Voice conversations: 23
```
