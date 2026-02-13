#!/usr/bin/env python3
"""
Gemini image generator script.
Generates images using Gemini's image generation capabilities via browser automation.

Usage:
    # Basic usage
    python scripts/run.py image_generator.py --prompt "your prompt here" --output output.png
    python scripts/run.py image_generator.py --prompt "sunset" --output images/sunset.png --show-browser

    # With reference image (NEW!)
    python scripts/run.py image_generator.py --prompt "犬を描いて" --reference-image ref.png --output output.png
"""

import sys
import json
import argparse
import time
from pathlib import Path
from patchright.sync_api import sync_playwright
import base64

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from config import (
    DATA_DIR,
    AUTH_INFO_FILE,
    STATE_FILE,
    OUTPUT_DIR,
    DEFAULT_TIMEOUT,
    GEMINI_URL,
    GEMINI_PRO_URL,
    NANOBANANA_URL
)
from browser_utils import BrowserFactory, StealthUtils

def ensure_output_dir():
    """Create output directory if it doesn't exist."""
    OUTPUT_DIR.mkdir(exist_ok=True)

def check_authenticated():
    """
    Check if user is authenticated with Google auth cookies.

    Uses STATE_FILE (state.json) as the primary check since it contains
    actual browser cookies. Verifies Google auth cookies exist, not just
    analytics cookies.

    This matches the NotebookLM skill pattern where state.json is the
    source of truth for authentication status.
    """
    # Primary check: state.json with cookies
    if not STATE_FILE.exists():
        return False

    try:
        with open(STATE_FILE, 'r') as f:
            state = json.load(f)

        # Verify we have cookies
        if 'cookies' not in state or len(state['cookies']) == 0:
            return False

        # Check for Google auth cookies specifically
        google_auth_cookie_names = [
            'SID', 'HSID', 'SSID', 'APISID', 'SAPISID',
            '__Secure-1PSID', '__Secure-3PSID',
            '__Secure-1PAPISID', '__Secure-3PAPISID'
        ]
        google_auth_cookies = [c for c in state['cookies']
                               if c['name'] in google_auth_cookie_names]

        if len(google_auth_cookies) < 3:
            print(f"⚠️  Missing Google auth cookies (found {len(google_auth_cookies)}, need 3+)")
            return False

        # Check if state file is not too old (7 days)
        import time
        age_days = (time.time() - STATE_FILE.stat().st_mtime) / 86400
        if age_days > 7:
            print(f"⚠️  Browser state is {age_days:.1f} days old, may need re-authentication")

        return True

    except Exception:
        return False

def generate_image(prompt: str, output_path: str, show_browser: bool = False, timeout: int = 180):
    """
    Generate image using Gemini with persistent browser context.

    Args:
        prompt: Image generation prompt
        output_path: Path to save generated image
        show_browser: Whether to show browser window
        timeout: Maximum wait time in seconds (default: 180)

    Returns:
        bool: True if successful
    """
    ensure_output_dir()

    print(f"🎨 Generating image with prompt: '{prompt}'")
    print(f"   Output: {output_path}")
    print(f"   Max wait time: {timeout}s")

    playwright = None
    context = None

    try:
        playwright = sync_playwright().start()

        # Use persistent context to maintain login session
        context = BrowserFactory.launch_persistent_context(
            playwright,
            headless=not show_browser
        )

        # Get or create page
        page = context.pages[0] if context.pages else context.new_page()

        # Navigate to Gemini
        print(f"   → Opening Gemini ({GEMINI_URL})...")
        page.goto(GEMINI_URL, wait_until="domcontentloaded", timeout=30000)

        # Wait for page to be ready
        page.wait_for_timeout(3000)

        # Check if redirected to sign-in
        if "accounts.google.com" in page.url or "signin" in page.url.lower():
            print("❌ Not authenticated. Run: python scripts/run.py auth_manager.py setup")
            context.close()
            playwright.stop()
            return False

        print("   → Gemini loaded")

        # Wait for UI to load
        page.wait_for_timeout(3000)

        # Try to switch to Pro mode if not already in it
        print("   → Checking/switching to Pro mode...")
        try:
            # Look for model selector or Pro mode toggle
            model_selectors = [
                'button:has-text("Gemini")',
                '[aria-label*="Model"]',
                '[aria-label*="model"]',
                'button:has-text("2.0")',
                'button:has-text("Pro")',
            ]
            for selector in model_selectors:
                try:
                    locator = page.locator(selector)
                    if locator.count() > 0 and locator.first.is_visible():
                        locator.first.click()
                        page.wait_for_timeout(1000)
                        # Look for Pro option in dropdown
                        pro_options = [
                            'text="2.5 Pro"',
                            'text="Gemini Pro"',
                            '[data-value*="pro"]',
                            'button:has-text("Pro")',
                        ]
                        for pro_sel in pro_options:
                            try:
                                pro_loc = page.locator(pro_sel)
                                if pro_loc.count() > 0:
                                    pro_loc.first.click()
                                    print("   ✓ Switched to Pro mode")
                                    page.wait_for_timeout(1000)
                                    break
                            except:
                                continue
                        break
                except:
                    continue
        except Exception as e:
            print(f"   → Pro mode switch not needed or failed: {e}")

        page.wait_for_timeout(2000)

        # Step 3: Find input field (Gemini interface)
        print("   → Finding input field...")
        input_selectors = [
            # Gemini specific selectors (no textarea - causes mismatch after image tool activation)
            'rich-textarea div[contenteditable="true"]',
            'div[contenteditable="true"][aria-label*="prompt"]',
            'div[contenteditable="true"][aria-label*="Prompt"]',
            'div[contenteditable="true"][aria-label*="メッセージ"]',
            'div[contenteditable="true"][data-placeholder]',
            'div[contenteditable="plaintext-only"]',
            'div[contenteditable="true"]',
        ]

        input_element = None
        # Try multiple times with wait
        for attempt in range(3):
            for selector in input_selectors:
                try:
                    if page.locator(selector).count() > 0:
                        input_element = page.locator(selector).first
                        if input_element.is_visible():
                            print(f"   ✓ Found input: {selector}")
                            break
                except:
                    continue
            if input_element:
                break
            print(f"   → Waiting for UI to load (attempt {attempt + 1}/3)...")
            page.wait_for_timeout(3000)

        if not input_element:
            print("❌ Could not find input field. UI may have changed.")
            print(f"   Current URL: {page.url}")
            print("   Try running with --show-browser to debug")
            context.close()
            playwright.stop()
            return False

        # Step 3.5: Activate "画像を作成" (Create Image) tool - NanoBanana
        print("   → Activating image generation tool...")
        tool_activated = False

        # Method 1: Try clicking canvas/image icon in the input area
        canvas_selectors = [
            'button[aria-label*="画像"]',
            'button[aria-label*="image"]',
            'button[aria-label*="canvas"]',
            '[data-tooltip*="画像"]',
            '[data-tooltip*="image"]',
            'mat-icon:has-text("image")',
            'mat-icon:has-text("brush")',
            'button:has(mat-icon)',
        ]

        for selector in canvas_selectors:
            try:
                locator = page.locator(selector)
                if locator.count() > 0:
                    for i in range(min(locator.count(), 5)):
                        elem = locator.nth(i)
                        if elem.is_visible():
                            elem.click()
                            print(f"   ✓ Clicked canvas/image icon: {selector}")
                            page.wait_for_timeout(1500)
                            tool_activated = True
                            break
                if tool_activated:
                    break
            except:
                continue

        # Close any modal/drawer that might have opened
        if tool_activated:
            print("   → Closing drawer/modal if opened...")
            try:
                # Try to close backdrop by pressing Escape or clicking close button
                close_selectors = [
                    'button[aria-label*="閉じる"]',
                    'button[aria-label*="Close"]',
                    'button[aria-label*="close"]',
                    '[mat-dialog-close]',
                ]

                for close_sel in close_selectors:
                    try:
                        close_btn = page.locator(close_sel)
                        if close_btn.count() > 0 and close_btn.first.is_visible():
                            close_btn.first.click()
                            print("   ✓ Closed drawer")
                            page.wait_for_timeout(500)
                            break
                    except:
                        continue

                # If no close button found, try pressing Escape
                page.keyboard.press("Escape")
                page.wait_for_timeout(500)

                # Wait for backdrop to disappear (short timeout)
                backdrop = page.locator('.mat-drawer-backdrop')
                if backdrop.count() > 0:
                    try:
                        backdrop.wait_for(state="hidden", timeout=1000)
                        print("   ✓ Backdrop dismissed")
                    except:
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(300)

            except Exception as e:
                print(f"   → Could not close drawer: {e}")

        # Method 2: Try clicking "ツール" (Tools) button
        if not tool_activated:
            tools_selectors = [
                'button:has-text("ツール")',
                'button:has-text("Tools")',
                'button[aria-label*="ツール"]',
                'button[aria-label*="Tools"]',
                '[data-test-id="tools-button"]',
            ]

            for selector in tools_selectors:
                try:
                    locator = page.locator(selector)
                    if locator.count() > 0 and locator.first.is_visible():
                        locator.first.click()
                        print("   ✓ Found Tools button")
                        page.wait_for_timeout(1000)

                        # Now look for "画像を作成" option
                        image_tool_selectors = [
                            'button:has-text("画像を作成")',
                            'div:has-text("画像を作成")',
                            '[role="menuitem"]:has-text("画像")',
                            'button:has-text("Create image")',
                            '[aria-label*="画像"]',
                        ]

                        for img_sel in image_tool_selectors:
                            try:
                                img_loc = page.locator(img_sel)
                                if img_loc.count() > 0 and img_loc.first.is_visible():
                                    img_loc.first.click()
                                    print("   ✓ Activated image generation tool (NanoBanana)")
                                    tool_activated = True
                                    page.wait_for_timeout(2000)
                                    break
                            except:
                                continue
                        break
                except:
                    continue

        if not tool_activated:
            print("   → Image tool not found, using direct prompt with generation keywords...")
            # Add image generation prefix to prompt
            if not any(kw in prompt.lower() for kw in ['generate', 'create', '生成', '作成', '描いて', '画像']):
                prompt = f"画像を生成してください: {prompt}"
                print(f"   → Modified prompt: {prompt}")

        # Re-find input element after image tool activation (DOM may have changed)
        print("   → Re-finding input field after tool activation...")
        input_element = None
        for attempt in range(3):
            for selector in [
                'rich-textarea div[contenteditable="true"]',
                'div[contenteditable="true"][aria-label*="prompt"]',
                'div[contenteditable="true"][aria-label*="メッセージ"]',
                'div[contenteditable="true"]',
            ]:
                try:
                    if page.locator(selector).count() > 0:
                        el = page.locator(selector).first
                        if el.is_visible():
                            input_element = el
                            break
                except:
                    continue
            if input_element:
                break
            page.wait_for_timeout(1000)

        if not input_element:
            print("   ❌ Input field not found after image tool activation")
            context.close()
            playwright.stop()
            return False

        # Type prompt
        print("   → Typing prompt...")
        page.wait_for_timeout(1000)

        # Try clicking input with force option
        try:
            input_element.click(force=True, timeout=5000)
        except:
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
                input_element.click(force=True, timeout=5000)
            except:
                print("   ⚠️ Click failed, trying focus via JS")
                input_element.evaluate('el => el.focus()')

        StealthUtils.random_delay(200, 500)

        # For contenteditable divs, use different approach
        try:
            # Try fill first (works for textareas)
            input_element.fill(prompt)
        except:
            # For contenteditable, use keyboard input or inner text
            try:
                input_element.evaluate(f'el => el.innerText = {repr(prompt)}')
            except:
                # Last resort: type character by character (slow but reliable)
                input_element.type(prompt)

        page.wait_for_timeout(500)

        # Step 4: Find and click send button
        print("   → Sending request...")
        send_selectors = [
            # Gemini specific selectors
            'button[aria-label*="送信"]',
            'button[aria-label*="Send"]',
            'button[aria-label*="submit"]',
            'button[aria-label*="Submit"]',
            'button.send-button',
            'button[mattooltip*="Send"]',
            # Icon buttons
            'button:has(mat-icon:has-text("send"))',
            'button:has(svg)',
            # Generic
            'button:has-text("生成")',
            'button:has-text("Generate")',
        ]

        send_button = None
        for selector in send_selectors:
            try:
                locator = page.locator(selector)
                if locator.count() > 0:
                    for i in range(locator.count()):
                        btn = locator.nth(i)
                        if btn.is_visible():
                            send_button = btn
                            print(f"   ✓ Found send button: {selector}")
                            break
                if send_button:
                    break
            except:
                continue

        if not send_button:
            # Try Enter key as fallback
            print("   → Send button not found, trying Enter key...")
            input_element.press("Enter")
        else:
            send_button.click()

        # Wait for response to start and scroll down
        page.wait_for_timeout(2000)
        try:
            page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
        except:
            pass

        # Wait for image generation
        print(f"   → Waiting for image generation (max {timeout}s)...")
        print("      This may take 30-180 seconds...")

        # Try to find generated image (improved selectors for Gemini)
        image_selectors = [
            # Gemini image selectors
            'img[src*="lh3.googleusercontent"]',
            'img[src*="googleusercontent"]',
            'img[src*="blob:"]',
            'img[src*="data:image"]',
            # Response area selectors
            'div[class*="response"] img',
            'div[class*="message"] img',
            'model-response img',
            '[data-message-id] img',
            'message-content img',
            # Canvas or generated image container
            'canvas',
            'img[alt*="generated"]',
            'img[alt*="image"]',
        ]

        image_found = False
        image_element = None
        start_time = time.time()

        # Optimized image search: prioritized selectors, fast polling
        priority_selectors = [
            'img[src*="lh3.googleusercontent"]',
            'img[src*="googleusercontent"]',
            'img[src*="blob:"]',
            'img[src*="data:image"]',
        ]
        fallback_selectors = [
            'div[class*="response"] img',
            'div[class*="message"] img',
            'model-response img',
            '[data-message-id] img',
            'message-content img',
            'canvas',
            'img[alt*="generated"]',
            'img[alt*="image"]',
        ]
        last_progress = 0

        while time.time() - start_time < timeout:
            elapsed = int(time.time() - start_time)
            if elapsed >= last_progress + 30:
                last_progress = elapsed
                print(f"      ... {elapsed}s elapsed")

            # Search priority selectors first (most likely to match)
            for selector in priority_selectors:
                try:
                    locator = page.locator(selector)
                    if locator.count() > 0:
                        img = locator.first
                        src = img.get_attribute('src') or ''
                        if 'googleusercontent' in src or src.startswith('blob:') or src.startswith('data:image'):
                            try:
                                img.scroll_into_view_if_needed()
                                page.wait_for_timeout(300)
                            except:
                                pass
                            bbox = img.bounding_box()
                            if bbox and bbox['width'] > 150 and bbox['height'] > 100:
                                print(f"   ✓ Image generated! ({selector}, size: {int(bbox['width'])}x{int(bbox['height'])})")
                                image_found = True
                                image_element = img
                                break
                except:
                    continue

            # If not found in priority, try fallback selectors (less frequently)
            if not image_found and elapsed % 5 == 0:
                for selector in fallback_selectors:
                    try:
                        locator = page.locator(selector)
                        if locator.count() > 0:
                            img = locator.first
                            bbox = img.bounding_box()
                            if bbox and bbox['width'] > 150 and bbox['height'] > 100:
                                print(f"   ✓ Image generated! ({selector}, size: {int(bbox['width'])}x{int(bbox['height'])})")
                                image_found = True
                                image_element = img
                                break
                    except:
                        continue

            if image_found:
                break

            # Check for error messages (every 5 seconds to reduce overhead)
            if elapsed % 5 == 0:
                error_texts = [
                    "画像を生成できません",
                    "生成できませんでした",
                    "申し訳",
                    "I cannot help",
                    "Unable to generate",
                    "Sorry"
                ]
                for error_text in error_texts:
                    try:
                        if page.locator(f'text="{error_text}"').count() > 0:
                            print("❌ Gemini declined to generate the image")
                            context.close()
                            playwright.stop()
                            return False
                    except:
                        pass

            page.wait_for_timeout(1000)

        if not image_found:
            print(f"❌ Timeout after {timeout}s - standard image not found")
            # Debug: list all images on page
            try:
                all_imgs = page.locator('img').all()
                print(f"   Debug: Found {len(all_imgs)} images on page")
                for i, img in enumerate(all_imgs[:5]):
                    src = img.get_attribute('src') or ''
                    visible = img.is_visible()
                    bbox = img.bounding_box() if img.is_visible() else None
                    size = f"{int(bbox['width'])}x{int(bbox['height'])}" if bbox else "N/A"
                    print(f"   Image {i}: visible={visible}, size={size}, src={src[:80]}...")
            except:
                pass

            # Try screenshot fallback: look for response container
            print("   → Trying screenshot fallback...")
            response_selectors = [
                'model-response',
                '[data-message-id]',
                'div[class*="response"]',
                'div[class*="model-response"]',
                'message-content',
            ]
            for selector in response_selectors:
                try:
                    resp = page.locator(selector).last
                    if resp.count() > 0:
                        bbox = resp.bounding_box()
                        if bbox and bbox['width'] > 150 and bbox['height'] > 100:
                            print(f"   ✓ Found response container: {selector}")
                            output_file = Path(output_path)
                            output_file.parent.mkdir(parents=True, exist_ok=True)
                            resp.screenshot(path=output_path)
                            print(f"\n✓ Image saved via screenshot: {output_path}")
                            context.close()
                            playwright.stop()
                            return True
                except:
                    continue

            print("❌ Could not capture image")
            context.close()
            playwright.stop()
            return False

        # Download image
        print("   → Downloading image...")

        try:
            # Get image source
            img_src = image_element.get_attribute("src")

            if img_src.startswith("data:"):
                # Base64 encoded image
                print("   → Saving base64 image...")
                img_data = img_src.split(",")[1]
                img_bytes = base64.b64decode(img_data)

                output_file = Path(output_path)
                output_file.parent.mkdir(parents=True, exist_ok=True)
                output_file.write_bytes(img_bytes)

            elif img_src.startswith("http"):
                # URL image
                print("   → Downloading from URL...")
                response = page.request.get(img_src)
                img_bytes = response.body()

                output_file = Path(output_path)
                output_file.parent.mkdir(parents=True, exist_ok=True)
                output_file.write_bytes(img_bytes)

            else:
                # Try screenshot as fallback
                print("   → Using screenshot fallback...")
                image_element.screenshot(path=output_path)

            print(f"\n✓ Image saved to: {output_path}")
            context.close()
            playwright.stop()
            return True

        except Exception as e:
            print(f"❌ Error downloading image: {e}")
            print("   → Trying screenshot fallback...")
            try:
                image_element.screenshot(path=output_path)
                print(f"✓ Image saved via screenshot: {output_path}")
                context.close()
                playwright.stop()
                return True
            except Exception as e2:
                print(f"❌ Screenshot also failed: {e2}")
                context.close()
                playwright.stop()
                return False

    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("   Try running with --show-browser to see what went wrong")
        if context:
            context.close()
        if playwright:
            playwright.stop()
        return False

def main():
    parser = argparse.ArgumentParser(description="Generate images with Gemini")
    parser.add_argument(
        "--prompt",
        required=True,
        help="Image generation prompt"
    )
    parser.add_argument(
        "--output",
        default="output/generated_image.png",
        help="Output file path (default: output/generated_image.png)"
    )
    parser.add_argument(
        "--reference-image",
        help="Reference image path for style extraction (optional)"
    )
    parser.add_argument(
        "--yaml-output",
        help="Save extracted YAML analysis to this path (optional)"
    )
    parser.add_argument(
        "--show-browser",
        action="store_true",
        help="Show browser window (useful for debugging)"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="Maximum wait time in seconds (default: 180)"
    )

    args = parser.parse_args()

    # Check authentication
    if not check_authenticated():
        print("❌ Not authenticated")
        print("   Run: python scripts/run.py auth_manager.py setup")
        return 1

    # Determine final prompt
    final_prompt = args.prompt

    # If reference image is provided, extract style and create optimized prompt
    if args.reference_image:
        print("\n" + "="*60)
        print("📷 Reference image mode enabled")
        print("="*60)

        # Step 1: Extract visual elements from reference image
        from prompt_extractor import extract_visual_prompt
        print("\n[Step 1/3] Extracting visual elements...")

        extract_result = extract_visual_prompt(
            image_path=args.reference_image,
            output_path=args.yaml_output,
            show_browser=args.show_browser,
            timeout=120
        )

        if not extract_result["success"]:
            print(f"❌ Failed to extract from reference image: {extract_result['error']}")
            return 1

        yaml_content = extract_result["yaml"]
        print("   ✓ Visual analysis complete")

        # Step 2: Generate optimized meta-prompt
        from meta_prompt import load_yaml, generate_meta_prompt
        print("\n[Step 2/3] Generating optimized prompt...")

        try:
            yaml_data = load_yaml(yaml_text=yaml_content)
            final_prompt = generate_meta_prompt(yaml_data, args.prompt)
            print(f"   ✓ Optimized prompt: {final_prompt[:100]}...")
        except Exception as e:
            print(f"⚠️  Warning: Could not parse YAML, using original prompt")
            print(f"   Error: {e}")

        print(f"\n[Step 3/3] Generating image...")
        print("="*60 + "\n")

    # Generate image
    success = generate_image(
        prompt=final_prompt,
        output_path=args.output,
        show_browser=args.show_browser,
        timeout=args.timeout
    )

    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
