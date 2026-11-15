import os
import time
from playwright.sync_api import sync_playwright

def run_visual_audit():
    os.makedirs('tmp/screenshots', exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 900})
        page = context.new_page()

        print("[*] Navigating to http://127.0.0.1:5176/login...")
        page.goto('http://127.0.0.1:5176/login')
        page.wait_for_load_state('networkidle')
        time.sleep(1)

        # 1. Login Page Default
        page.screenshot(path='tmp/screenshots/01_login_default.png', full_page=True)
        print("[*] Captured tmp/screenshots/01_login_default.png")

        # 2. Toggle Theme on Login
        theme_toggle = page.query_selector('.theme-toggle')
        if theme_toggle:
            theme_toggle.click()
            time.sleep(1)
            page.screenshot(path='tmp/screenshots/02_login_toggled.png', full_page=True)
            print("[*] Captured tmp/screenshots/02_login_toggled.png")

        # 3. Log In
        identity_input = page.wait_for_selector('#login-identity', timeout=5000)
        password_input = page.wait_for_selector('#login-password', timeout=5000)
        submit_btn = page.wait_for_selector('#login-submit', timeout=5000)

        identity_input.fill('dummy_user')
        password_input.fill('password123')
        submit_btn.click()

        time.sleep(3)
        page.wait_for_load_state('networkidle')
        print(f"[*] Navigated to {page.url}")

        # 4. Dashboard View 1
        page.screenshot(path='tmp/screenshots/03_dashboard_view1.png', full_page=True)
        print("[*] Captured tmp/screenshots/03_dashboard_view1.png")

        # 5. Toggle Theme on Dashboard
        theme_toggle_dash = page.query_selector('.theme-toggle')
        if theme_toggle_dash:
            theme_toggle_dash.click()
            time.sleep(1)
            page.screenshot(path='tmp/screenshots/04_dashboard_view2.png', full_page=True)
            print("[*] Captured tmp/screenshots/04_dashboard_view2.png")

        # 6. Click on the first project's 'Open Workspace' button
        open_btn = page.query_selector('button:has-text("Open Workspace")')
        if open_btn:
            open_btn.click()
            time.sleep(2)
            page.wait_for_load_state('networkidle')
            print(f"[*] Clicked Open Workspace, now at: {page.url}")
            page.screenshot(path='tmp/screenshots/05_project_overview.png', full_page=True)
            print("[*] Captured tmp/screenshots/05_project_overview.png")

            # Toggle theme in project view
            theme_toggle_proj = page.query_selector('.theme-toggle')
            if theme_toggle_proj:
                theme_toggle_proj.click()
                time.sleep(1)
                page.screenshot(path='tmp/screenshots/06_project_overview_toggled.png', full_page=True)
                print("[*] Captured tmp/screenshots/06_project_overview_toggled.png")

        browser.close()
        print("[*] Visual browser audit completed successfully!")

if __name__ == '__main__':
    run_visual_audit()
