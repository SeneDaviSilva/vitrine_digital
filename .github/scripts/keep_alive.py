from playwright.sync_api import sync_playwright

# Use o link público de qualquer loja cadastrada (com ?loja=...)
APP_URL = "https://vitrine-digital.streamlit.app/?loja=COLE_AQUI_O_TOKEN_DA_LOJA"


def _tentar_acordar(page) -> bool:
    for frame in [page, *page.frames]:
        try:
            btn = frame.locator("button", has_text="Yes, get this app back up!")
            if btn.count() > 0 and btn.first.is_visible():
                btn.first.click()
                return True
        except Exception:
            continue
    return False


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        print(f"Acessando {APP_URL}...")
        page.goto(APP_URL, wait_until="domcontentloaded", timeout=60000)

        # Aguarda a execução do JS e a abertura do WebSocket do Streamlit
        page.wait_for_timeout(12000)

        if _tentar_acordar(page):
            print("App estava hibernando. Botão acionado, aguardando inicialização...")
            page.wait_for_timeout(35000)
        else:
            print("App online e WebSocket ativo.")

        browser.close()


if __name__ == "__main__":
    main()