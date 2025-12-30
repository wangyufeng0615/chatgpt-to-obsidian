#!/usr/bin/env python3
"""
ChatGPT to Obsidian Migrator

Converts ChatGPT exported conversations to Obsidian markdown files.
Supports incremental import - only processes new or updated conversations.

Usage:
    python migrate.py <source_dir> <output_dir> [--force]

Arguments:
    source_dir  Path to extracted ChatGPT export folder (contains conversations.json)
    output_dir  Path to Obsidian vault folder for output
    --force     Re-import all conversations, ignoring existing files
"""

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def sanitize_filename(name: str) -> str:
    """Remove or replace characters that are invalid in filenames."""
    invalid_chars = r'[<>:"/\\|?*\x00-\x1f]'
    name = re.sub(invalid_chars, "_", name)
    name = name.strip(" .")
    if len(name) > 100:
        name = name[:100]
    return name or "Untitled"


def timestamp_to_datetime(ts) -> Optional[datetime]:
    """Convert Unix timestamp to datetime."""
    if ts is None:
        return None
    try:
        if ts > 2000000000:
            ts = ts / 1000
        if ts > 2000000000:
            return None
        return datetime.fromtimestamp(ts)
    except (ValueError, OSError):
        return None


def iso_to_datetime(iso_str: str) -> Optional[datetime]:
    """Convert ISO format string to datetime."""
    if not iso_str:
        return None
    try:
        iso_str = iso_str.replace("+00:00", "Z").replace("Z", "")
        if "." in iso_str:
            return datetime.fromisoformat(iso_str.split(".")[0])
        return datetime.fromisoformat(iso_str)
    except ValueError:
        return None


def scan_existing_conversations(output_dir: Path) -> Dict[str, Tuple[str, Optional[datetime]]]:
    """
    Scan existing markdown files to find already imported conversations.
    Returns dict mapping conversation_id to (filename, update_time).
    """
    existing = {}
    if not output_dir.exists():
        return existing

    for md_file in output_dir.glob("*.md"):
        try:
            with open(md_file, "r", encoding="utf-8") as f:
                content = f.read(2000)

            if not content.startswith("---"):
                continue

            end_idx = content.find("---", 3)
            if end_idx == -1:
                continue

            frontmatter = content[3:end_idx]

            conv_id_match = re.search(
                r"^conversation_id:\s*[\"']?([a-f0-9-]+)[\"']?\s*$",
                frontmatter,
                re.MULTILINE,
            )
            if not conv_id_match:
                continue

            conv_id = conv_id_match.group(1)

            update_time = None
            updated_match = re.search(r"^updated:\s*(.+)\s*$", frontmatter, re.MULTILINE)
            if updated_match:
                update_str = updated_match.group(1).strip().strip("\"'")
                try:
                    update_time = datetime.strptime(update_str, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass

            existing[conv_id] = (md_file.name, update_time)
        except Exception:
            continue

    return existing


def build_file_mapping(source_dir: Path) -> dict:
    """Build a mapping from asset pointers to actual filenames."""
    file_map = {}

    # Root level files
    for file in source_dir.iterdir():
        if file.is_file():
            name = file.name
            if name.startswith("file_") and "-sanitized." in name:
                match = re.match(r"file_([a-f0-9]+)-sanitized\.(.+)", name)
                if match:
                    file_id = match.group(1)
                    file_map[f"file_{file_id}"] = name
                    file_map[f"sediment://file_{file_id}"] = name
            elif name.startswith("file-"):
                file_map[name] = name
                match = re.match(r"(file-[A-Za-z0-9]+)-(.+)\.([a-zA-Z]+)$", name)
                if match:
                    short_id = match.group(1)
                    file_map[short_id] = name
                    file_map[f"file-service://{short_id}"] = name

    # User folders
    for folder in source_dir.iterdir():
        if folder.is_dir() and folder.name.startswith("user-"):
            for file in folder.iterdir():
                if file.is_file() and file.name.startswith("file_"):
                    name = file.name
                    match = re.match(r"(file_[a-f0-9]+)-[a-f0-9-]+\.(.+)", name)
                    if match:
                        main_id = match.group(1)
                        file_map[f"sediment://{main_id}"] = f"user/{name}"
                        file_map[main_id] = f"user/{name}"

    # Audio in UUID folders
    for folder in source_dir.iterdir():
        if folder.is_dir() and re.match(r"^[a-f0-9]{8}-", folder.name):
            audio_dir = folder / "audio"
            if audio_dir.exists():
                for audio_file in audio_dir.iterdir():
                    if audio_file.is_file() and audio_file.suffix == ".wav":
                        name = audio_file.name
                        match = re.match(r"(file_[a-f0-9]+)-[a-f0-9-]+\.wav", name)
                        if match:
                            main_id = match.group(1)
                            file_map[f"sediment://{main_id}"] = name
                            file_map[main_id] = name

    # DALL-E generations
    dalle_dir = source_dir / "dalle-generations"
    if dalle_dir.exists():
        for file in dalle_dir.iterdir():
            if file.is_file():
                file_map[f"dalle:{file.name}"] = f"dalle-generations/{file.name}"

    return file_map


def copy_all_attachments(source_dir: Path, attachments_dir: Path) -> int:
    """Copy all attachments to output directory."""
    attachments_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    media_extensions = {
        ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg",
        ".wav", ".mp3", ".m4a", ".ogg", ".webm",
    }

    # Root level files
    for file in source_dir.iterdir():
        if file.is_file() and file.suffix.lower() in media_extensions:
            dest = attachments_dir / file.name
            if not dest.exists():
                shutil.copy2(file, dest)
                copied += 1

    # User folders
    for folder in source_dir.iterdir():
        if folder.is_dir() and folder.name.startswith("user-"):
            user_dest = attachments_dir / "user"
            user_dest.mkdir(exist_ok=True)
            for file in folder.iterdir():
                if file.is_file() and file.suffix.lower() in media_extensions:
                    dest = user_dest / file.name
                    if not dest.exists():
                        shutil.copy2(file, dest)
                        copied += 1

    # DALL-E generations
    dalle_src = source_dir / "dalle-generations"
    if dalle_src.exists():
        dalle_dest = attachments_dir / "dalle-generations"
        dalle_dest.mkdir(exist_ok=True)
        for file in dalle_src.iterdir():
            if file.is_file():
                dest = dalle_dest / file.name
                if not dest.exists():
                    shutil.copy2(file, dest)
                    copied += 1

    # Audio in UUID folders
    for folder in source_dir.iterdir():
        if folder.is_dir() and re.match(r"^[a-f0-9]{8}-", folder.name):
            audio_dir = folder / "audio"
            if audio_dir.exists():
                for audio_file in audio_dir.iterdir():
                    if audio_file.is_file():
                        dest = attachments_dir / audio_file.name
                        if not dest.exists():
                            shutil.copy2(audio_file, dest)
                            copied += 1

    return copied


def resolve_asset_pointer(pointer: str, file_map: dict) -> Optional[str]:
    """Resolve an asset pointer to an actual filename."""
    if not pointer:
        return None
    if pointer in file_map:
        return file_map[pointer]
    if pointer.startswith("sediment://"):
        file_id = pointer.replace("sediment://", "")
        if file_id in file_map:
            return file_map[file_id]
        for key, value in file_map.items():
            if file_id in key or key.endswith(file_id):
                return value
    if pointer.startswith("file-service://"):
        file_id = pointer.replace("file-service://", "")
        if file_id in file_map:
            return file_map[file_id]
    return None


def extract_content(content: dict, file_map: dict) -> Tuple[str, List[Tuple[str, str]]]:
    """Extract text and attachments from message content."""
    if not content:
        return "", []

    content_type = content.get("content_type", "text")
    attachments = []
    texts = []

    if content_type == "text":
        parts = content.get("parts", [])
        for part in parts:
            if isinstance(part, str):
                texts.append(part)

    elif content_type == "code":
        code = content.get("text", "")
        language = content.get("language", "")
        texts.append(f"```{language}\n{code}\n```")

    elif content_type == "multimodal_text":
        parts = content.get("parts", [])
        for part in parts:
            if isinstance(part, str):
                texts.append(part)
            elif isinstance(part, dict):
                part_type = part.get("content_type", "")
                if part_type == "image_asset_pointer":
                    pointer = part.get("asset_pointer", "")
                    filename = resolve_asset_pointer(pointer, file_map)
                    if filename:
                        attachments.append(("image", filename))
                    else:
                        texts.append("[Image not found]")
                elif part_type == "real_time_user_audio_video_asset_pointer":
                    audio_pointer = part.get("audio_asset_pointer", {})
                    if audio_pointer:
                        pointer = audio_pointer.get("asset_pointer", "")
                        filename = resolve_asset_pointer(pointer, file_map)
                        if filename:
                            attachments.append(("audio", filename))
                        else:
                            texts.append("[Voice message]")
                elif part_type == "audio_asset_pointer":
                    pointer = part.get("asset_pointer", "")
                    filename = resolve_asset_pointer(pointer, file_map)
                    if filename:
                        attachments.append(("audio", filename))
                elif part_type == "audio_transcription":
                    nested_parts = part.get("parts", [])
                    for nested_part in nested_parts:
                        if isinstance(nested_part, str):
                            texts.append(nested_part)
                elif part_type == "app_pairing_content":
                    texts.append("> [App pairing]")
                elif "asset_pointer" in part:
                    pointer = part.get("asset_pointer", "")
                    filename = resolve_asset_pointer(pointer, file_map)
                    if filename:
                        ext = Path(filename).suffix.lower()
                        if ext in {".wav", ".mp3", ".m4a", ".ogg"}:
                            attachments.append(("audio", filename))
                        else:
                            attachments.append(("file", filename))

    elif content_type == "thoughts":
        thoughts = content.get("thoughts", [])
        if thoughts:
            texts.append("\n> [!note]- AI Thinking Process")
            for thought in thoughts:
                if isinstance(thought, dict):
                    summary = thought.get("summary", "")
                    thought_content = thought.get("content", "")
                    if summary:
                        texts.append(f"> **{summary}**")
                    if thought_content:
                        for line in thought_content.split("\n"):
                            texts.append(f"> {line}")
                elif isinstance(thought, str):
                    texts.append(f"> {thought}")

    elif content_type == "reasoning_recap":
        recap_content = content.get("content", "")
        if recap_content:
            texts.append("\n> [!summary]- Reasoning Summary")
            for line in recap_content.split("\n"):
                texts.append(f"> {line}")

    elif content_type == "audio_transcription":
        parts = content.get("parts", [])
        for part in parts:
            if isinstance(part, str):
                texts.append(part)

    elif content_type == "execution_output":
        output_text = content.get("text", "")
        if output_text:
            texts.append(f"```\n{output_text}\n```")

    elif content_type == "tether_browsing_display":
        result = content.get("result", "")
        summary = content.get("summary", "")
        if summary:
            texts.append(f"> [!quote] Web Search Result\n> {summary}")
        if result:
            texts.append(result)

    elif content_type == "tether_quote":
        quote_text = content.get("text", "")
        if quote_text:
            texts.append(f"> {quote_text}")

    elif content_type == "system_error":
        error_text = content.get("text", "")
        if error_text:
            texts.append(f"> [!warning] System Error\n> {error_text}")

    elif content_type == "computer_output":
        output_text = content.get("text", "")
        if output_text:
            texts.append(f"```\n{output_text}\n```")

    elif content_type == "user_editable_context":
        user_profile = content.get("user_profile", "")
        user_instructions = content.get("user_instructions", "")
        if user_profile or user_instructions:
            texts.append("\n> [!info]- Custom Instructions")
            if user_profile:
                texts.append("> **Profile:**")
                for line in user_profile.split("\n"):
                    texts.append(f"> {line}")
            if user_instructions:
                texts.append("> **Instructions:**")
                for line in user_instructions.split("\n"):
                    texts.append(f"> {line}")

    elif content_type == "super_widget":
        widgets = content.get("widgets", {})
        navlinks = widgets.get("navlinks", [])
        if navlinks:
            texts.append("\n> [!tip] Search Results")
            for link in navlinks[:5]:
                title = link.get("title", "")
                url = link.get("url", "")
                snippet = link.get("snippet", "")
                if title and url:
                    texts.append(f"> - [{title}]({url})")
                    if snippet:
                        texts.append(f">   {snippet[:100]}...")

    elif content_type == "app_pairing_content":
        texts.append("> [App pairing content]")

    return "\n".join(texts), attachments


def extract_messages(mapping: dict, file_map: dict) -> list:
    """Extract messages from the conversation mapping in order."""
    if not mapping:
        return []

    # Find root node
    root_id = None
    for node_id, node in mapping.items():
        if node.get("parent") is None:
            root_id = node_id
            break

    if root_id is None:
        root_id = mapping.get("client-created-root") and "client-created-root"
        if not root_id:
            return []

    messages = []
    current_id = root_id
    visited = set()

    while current_id and current_id not in visited:
        visited.add(current_id)
        node = mapping.get(current_id)
        if not node:
            break

        message = node.get("message")
        if message:
            author = message.get("author", {})
            role = author.get("role", "unknown")
            content = message.get("content", {})
            metadata = message.get("metadata", {})

            content_type = content.get("content_type", "")
            is_hidden = metadata.get("is_visually_hidden_from_conversation", False)

            # Include user_editable_context even if hidden
            if is_hidden and content_type != "user_editable_context":
                pass
            elif role in ("user", "assistant", "tool"):
                text, attachments = extract_content(content, file_map)
                if text.strip() or attachments:
                    is_voice = metadata.get("voice_mode_message", False)
                    tool_name = author.get("name", "") if role == "tool" else ""
                    messages.append({
                        "role": role,
                        "content": text.strip(),
                        "attachments": attachments,
                        "is_voice": is_voice,
                        "tool_name": tool_name,
                    })

        children = node.get("children", [])
        current_id = children[0] if children else None

    return messages


def format_conversation_to_markdown(conversation: dict, file_map: dict) -> Optional[str]:
    """Convert a single conversation to markdown format."""
    title = conversation.get("title", "Untitled Conversation")
    conversation_id = conversation.get("conversation_id", conversation.get("id", ""))
    create_time = conversation.get("create_time")
    update_time = conversation.get("update_time")
    mapping = conversation.get("mapping", {})

    lines = []

    # YAML frontmatter
    lines.append("---")
    lines.append(f'title: "{title.replace(chr(34), chr(39))}"')
    lines.append("source: ChatGPT")
    if conversation_id:
        lines.append(f"conversation_id: {conversation_id}")

    create_dt = timestamp_to_datetime(create_time)
    if create_dt:
        lines.append(f'created: {create_dt.strftime("%Y-%m-%d %H:%M:%S")}')

    update_dt = timestamp_to_datetime(update_time)
    if update_dt:
        lines.append(f'updated: {update_dt.strftime("%Y-%m-%d %H:%M:%S")}')

    lines.append("tags:")
    lines.append("  - chatgpt")
    lines.append("  - ai-conversation")
    lines.append("---")
    lines.append("")
    lines.append(f"# {title}")
    lines.append("")

    messages = extract_messages(mapping, file_map)
    if not messages:
        return None

    for msg in messages:
        role = msg["role"]
        content = msg["content"]
        attachments = msg.get("attachments", [])
        is_voice = msg.get("is_voice", False)
        tool_name = msg.get("tool_name", "")

        if role == "user":
            header = "## User (Voice)" if is_voice else "## User"
        elif role == "assistant":
            header = "## Assistant"
        elif role == "tool":
            header = f"### Tool: {tool_name}" if tool_name else "### Tool Output"
        else:
            header = f"## {role.title()}"

        lines.append(header)
        lines.append("")

        for _, filename in attachments:
            lines.append(f"![[attachments/{filename}]]")
            lines.append("")

        if content:
            lines.append(content)
        lines.append("")

    return "\n".join(lines)


def convert_group_chats(source_dir: Path, output_dir: Path, file_map: dict) -> int:
    """Convert group chats to markdown."""
    group_file = source_dir / "group_chats.json"
    if not group_file.exists():
        return 0

    with open(group_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    chats = data.get("chats", [])
    converted = 0

    for chat in chats:
        name = chat.get("name", "Untitled Group Chat")
        messages = chat.get("messages", [])
        created_at = chat.get("created_at")

        if not messages:
            continue

        lines = []
        lines.append("---")
        lines.append(f'title: "{name.replace(chr(34), chr(39))}"')
        lines.append("source: ChatGPT")
        lines.append("type: group-chat")

        create_dt = iso_to_datetime(created_at)
        if create_dt:
            lines.append(f'created: {create_dt.strftime("%Y-%m-%d %H:%M:%S")}')

        lines.append("tags:")
        lines.append("  - chatgpt")
        lines.append("  - group-chat")
        lines.append("---")
        lines.append("")
        lines.append(f"# {name}")
        lines.append("")

        for msg in reversed(messages):
            role = msg.get("role", "unknown")
            text = msg.get("text", "")
            lines.append("## User" if role == "user" else "## Assistant")
            lines.append("")
            lines.append(text)
            lines.append("")

        date_prefix = create_dt.strftime("%Y-%m-%d_") if create_dt else ""
        filename = f"{date_prefix}[Group] {sanitize_filename(name)}.md"

        with open(output_dir / filename, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        converted += 1

    return converted


def migrate(source_dir: str, output_dir: str, force_full: bool = False) -> dict:
    """
    Main migration function.

    Args:
        source_dir: Path to extracted ChatGPT export folder
        output_dir: Path to Obsidian vault folder for output
        force_full: If True, re-import all conversations

    Returns:
        Dictionary with migration statistics
    """
    source_path = Path(source_dir)
    output_path = Path(output_dir)
    attachments_path = output_path / "attachments"

    if not (source_path / "conversations.json").exists():
        raise ValueError(f"conversations.json not found in {source_dir}")

    output_path.mkdir(parents=True, exist_ok=True)

    # Copy attachments
    copied_files = copy_all_attachments(source_path, attachments_path)

    # Build file mapping
    file_map = build_file_mapping(source_path)

    # Scan existing for incremental import
    existing = {} if force_full else scan_existing_conversations(output_path)
    print(f"Found {len(existing)} existing conversations")

    # Load conversations
    with open(source_path / "conversations.json", "r", encoding="utf-8") as f:
        conversations = json.load(f)

    used_filenames = {}
    stats = {
        "new": 0,
        "updated": 0,
        "unchanged": 0,
        "skipped_empty": 0,
        "voice": 0,
        "custom_instructions": 0,
    }

    for conv in conversations:
        conversation_id = conv.get("conversation_id", conv.get("id", ""))
        update_time = conv.get("update_time")

        # Check if already exists
        if conversation_id and conversation_id in existing:
            existing_filename, existing_update_time = existing[conversation_id]
            new_update_time = timestamp_to_datetime(update_time)

            if existing_update_time and new_update_time:
                time_diff = abs((new_update_time - existing_update_time).total_seconds())
                if time_diff < 2:
                    stats["unchanged"] += 1
                    continue

            # Remove old file
            old_file = output_path / existing_filename
            if old_file.exists():
                old_file.unlink()
            is_update = True
        else:
            is_update = False

        # Generate filename
        title = conv.get("title", "Untitled")
        create_time = conv.get("create_time")
        create_dt = timestamp_to_datetime(create_time)
        date_prefix = create_dt.strftime("%Y-%m-%d_") if create_dt else ""

        base_filename = sanitize_filename(title)
        filename = f"{date_prefix}{base_filename}"

        if filename in used_filenames:
            used_filenames[filename] += 1
            filename = f"{filename}_{used_filenames[filename]}"
        else:
            used_filenames[filename] = 1

        # Generate markdown
        markdown = format_conversation_to_markdown(conv, file_map)
        if markdown is None:
            stats["skipped_empty"] += 1
            continue

        if "(Voice)" in markdown:
            stats["voice"] += 1
        if "Custom Instructions" in markdown:
            stats["custom_instructions"] += 1

        with open(output_path / f"{filename}.md", "w", encoding="utf-8") as f:
            f.write(markdown)

        if is_update:
            stats["updated"] += 1
        else:
            stats["new"] += 1

    # Group chats
    group_count = convert_group_chats(source_path, output_path, file_map)

    return {
        "new_conversations": stats["new"],
        "updated_conversations": stats["updated"],
        "unchanged_conversations": stats["unchanged"],
        "voice_conversations": stats["voice"],
        "with_custom_instructions": stats["custom_instructions"],
        "group_chats": group_count,
        "attachments_copied": copied_files,
        "output_dir": str(output_path),
    }


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    source_dir = sys.argv[1]
    output_dir = sys.argv[2]
    force_full = "--force" in sys.argv

    try:
        result = migrate(source_dir, output_dir, force_full)

        print("\n=== Migration Complete ===")
        print(f"New conversations: {result['new_conversations']}")
        print(f"Updated conversations: {result['updated_conversations']}")
        print(f"Unchanged (skipped): {result['unchanged_conversations']}")
        print(f"Voice conversations: {result['voice_conversations']}")
        print(f"With custom instructions: {result['with_custom_instructions']}")
        print(f"Group chats: {result['group_chats']}")
        print(f"Attachments copied: {result['attachments_copied']}")
        print(f"Output: {result['output_dir']}")

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
