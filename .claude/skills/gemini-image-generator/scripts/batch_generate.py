#!/usr/bin/env python3
"""
Batch image generator from markdown prompt file.
Generates multiple images from prompts defined in a markdown file.
"""

import sys
import re
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from image_generator import generate_image, check_authenticated

def parse_prompts_from_markdown(md_path: str) -> list:
    """Parse prompts from markdown file."""
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    prompts = []

    # Split by sections (## で始まる)
    sections = re.split(r'\n## \d+\.', content)

    for section in sections[1:]:  # Skip header
        # Extract filename
        filename_match = re.search(r'\*\*ファイル名\*\*:\s*`([^`]+)`', section)
        if not filename_match:
            continue
        filename = filename_match.group(1)

        # Extract prompt (inside ```)
        prompt_match = re.search(r'```\n([\s\S]*?)\n```', section)
        if not prompt_match:
            continue
        prompt = prompt_match.group(1).strip()

        # Extract type
        type_match = re.search(r'\*\*タイプ\*\*:\s*(フォトリアル|図解)', section)
        img_type = 'photo' if type_match and 'フォトリアル' in type_match.group(1) else 'infographic'

        prompts.append({
            'filename': filename,
            'prompt': prompt,
            'type': img_type
        })

    return prompts

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Batch generate images from markdown")
    parser.add_argument("--input", required=True, help="Input markdown file with prompts")
    parser.add_argument("--output-dir", required=True, help="Output directory for images")
    parser.add_argument("--show-browser", action="store_true", help="Show browser window")
    parser.add_argument("--timeout", type=int, default=180, help="Timeout per image (seconds)")
    parser.add_argument("--start-from", type=int, default=1, help="Start from image number")
    args = parser.parse_args()

    # Check auth
    if not check_authenticated():
        print("❌ Not authenticated. Run: python scripts/run.py auth_manager.py setup")
        return 1

    # Parse prompts
    prompts = parse_prompts_from_markdown(args.input)
    print(f"📋 Found {len(prompts)} prompts to generate")

    # Create output directory
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Generate images
    success_count = 0
    fail_count = 0

    for i, item in enumerate(prompts, 1):
        if i < args.start_from:
            print(f"⏭️  Skipping {i}/{len(prompts)}: {item['filename']}")
            continue

        print(f"\n{'='*60}")
        print(f"🖼️  Generating {i}/{len(prompts)}: {item['filename']}")
        print(f"   Type: {item['type']}")
        print(f"{'='*60}")

        output_path = output_dir / item['filename']

        # Skip if already exists
        if output_path.exists():
            print(f"   ⏭️  Already exists, skipping")
            success_count += 1
            continue

        success = generate_image(
            prompt=item['prompt'],
            output_path=str(output_path),
            show_browser=args.show_browser,
            timeout=args.timeout
        )

        if success:
            success_count += 1
            print(f"   ✅ Success!")
        else:
            fail_count += 1
            print(f"   ❌ Failed!")

        # Wait between generations to avoid rate limiting
        if i < len(prompts):
            print("   ⏳ Waiting 5 seconds before next generation...")
            time.sleep(5)

    print(f"\n{'='*60}")
    print(f"📊 Results: {success_count} success, {fail_count} failed")
    print(f"{'='*60}")

    return 0 if fail_count == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
