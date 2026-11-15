import time
from playwright.sync_api import sync_playwright

def capture():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 900})
        page = context.new_page()

        page.goto('http://127.0.0.1:5176/login')
        page.wait_for_selector('#login-identity').fill('dummy_user')
        page.wait_for_selector('#login-password').fill('password123')
        page.wait_for_selector('#login-submit').click()
        time.sleep(2)

        # Select first project by clicking Open Workspace
        open_btn = page.wait_for_selector('button:has-text("Open Workspace")')
        open_btn.click()
        time.sleep(2)
        page.wait_for_load_state('networkidle')
        print(f"[*] Opened workspace, at: {page.url}")

        for path, name in [
            ('/dataset', '07_dataset_intelligence.png'),
            ('/features', '08_feature_engineering.png'),
            ('/training', '09_model_training.png'),
            ('/explainability', '10_shap_explainability.png'),
            ('/assistant', '11_ai_assistant.png')
        ]:
            link = page.wait_for_selector(f'a[href="{path}"]')
            link.click()
            time.sleep(1.5)
            page.screenshot(path=f'tmp/screenshots/{name}', full_page=True)
            print(f'[*] Captured {name}')

        browser.close()
        print('[*] All workspace pages captured successfully!')

if __name__ == '__main__':
    capture()
