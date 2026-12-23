import sys
import os
import re
import json
import requests
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright

try:
    from google.oauth2 import service_account
    import google.auth.transport.requests
except ImportError:
    service_account = None

try:
    from playwright_stealth import stealth_sync
except ImportError:
    stealth_sync = None

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

GREEN_API_INSTANCE = os.environ.get("GREEN_API_INSTANCE")
GREEN_API_TOKEN = os.environ.get("GREEN_API_TOKEN")
GREEN_API_GROUP_ID = os.environ.get("GREEN_API_GROUP_ID")

GOOGLE_CREDENTIALS_JSON = os.environ.get("GOOGLE_CREDENTIALS_JSON")

URL_WORKER = "https://orange-star-d066.claudiokennedymorgy.workers.dev"
FIREBASE_BASE_URL = "https://meublog-apks-default-rtdb.firebaseio.com"

PAGINA_INICIAL_BLOG = "https://k-404modapk.blogspot.com/"
FOTO_OFICIAL_SITE = "https://k-404modapk.blogspot.com/favicon.ico"

DOMINIOS_IGNORADOS = (
    "yandex", "mc.yandex", "google-analytics", "googletagmanager",
    "facebook", "doubleclick", "cdn-cgi", "challenge-platform",
    "accszone", "googlesyndication", "adservice"
)


def notificar_google_indexing_api(url_para_indexar):
    if not GOOGLE_CREDENTIALS_JSON or not service_account:
        return
    url_limpa = url_para_indexar.split("?")[0].rstrip("/") if url_para_indexar else url_para_indexar
    try:
        info = json.loads(GOOGLE_CREDENTIALS_JSON)
        scopes = ["https://www.googleapis.com/auth/indexing"]
        credentials = service_account.Credentials.from_service_account_info(info, scopes=scopes)
        credentials.refresh(google.auth.transport.requests.Request())
        res = requests.post(
            "https://indexing.googleapis.com/v3/urlNotifications:publish",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {credentials.token}"},
            json={"url": url_limpa, "type": "URL_UPDATED"},
            timeout=20,
        )
        if res.status_code == 200:
            print(f"🚀 Google Indexing API OK -> {url_limpa}")
        else:
            print(f"❌ Google Indexing API ({res.status_code}): {res.text}")
    except Exception as e:
        print(f"❌ Erro Google Indexing API: {e}")


def enviar_notificacao_telegram(nome_jogo, versao_jogo, id_jogo):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    mensagem = (
        f"🔥 <b>JOGO ATUALIZADO!</b>\n\n"
        f"🎮 <b>Jogo:</b> {nome_jogo}\n"
        f"📦 <b>Versão:</b> {versao_jogo}\n"
        f"🔗 <b>Página:</b> <a href='{PAGINA_INICIAL_BLOG}'>Baixar no Blog</a>"
    )
    try:
        res = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto",
            json={"chat_id": TELEGRAM_CHAT_ID, "photo": FOTO_OFICIAL_SITE, "caption": mensagem, "parse_mode": "HTML"},
            timeout=20,
        )
        if res.status_code != 200:
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem, "parse_mode": "HTML"},
                timeout=20,
            )
    except Exception as e:
        print(f"❌ Erro Telegram: {e}")


def enviar_notificacao_whatsapp(nome_jogo, versao_jogo, id_jogo):
    if not GREEN_API_INSTANCE or not GREEN_API_TOKEN or not GREEN_API_GROUP_ID:
        return
    chat_id = GREEN_API_GROUP_ID.strip()
    if not chat_id.endswith(("@g.us", "@c.us")):
        chat_id = f"{chat_id}@g.us"
    mensagem = (
        f"🔥 *JOGO ATUALIZADO!*\n\n"
        f"🎮 *Jogo:* {nome_jogo}\n"
        f"📦 *Versão:* {versao_jogo}\n"
        f"🔗 *Página:* {PAGINA_INICIAL_BLOG}"
    )
    try:
        res = requests.post(
            f"https://api.green-api.com/waInstance{GREEN_API_INSTANCE}/sendFileByUrl/{GREEN_API_TOKEN}",
            json={"chatId": chat_id, "urlFile": FOTO_OFICIAL_SITE, "fileName": "icon.ico", "caption": mensagem},
            timeout=20,
        )
        if res.status_code != 200:
            requests.post(
                f"https://api.green-api.com/waInstance{GREEN_API_INSTANCE}/sendMessage/{GREEN_API_TOKEN}",
                json={"chatId": chat_id, "message": mensagem},
                timeout=20,
            )
    except Exception as e:
        print(f"❌ Erro WhatsApp: {e}")


def buscar_dados_atuais_firebase(id_jogo):
    try:
        res = requests.get(f"{FIREBASE_BASE_URL}/links/{id_jogo}.json", timeout=15)
        if res.status_code == 200 and res.text != "null":
            return res.json() or {}
    except Exception as e:
        print(f"Erro ao consultar Firebase: {e}")
    return {}


def extrair_id_jogo(url_origem):
    url_limpa = url_origem.split("?")[0].rstrip("/")
    partes = [p for p in url_limpa.split("/") if p and p not in ("download", "file") and not p.isdigit()]
    id_jogo = partes[-1] if partes else "jogo"
    return id_jogo.replace(".html", "").replace(".apk", "")


def extrair_versao(texto):
    if not texto:
        return None
    m = re.search(r"(?i)\bv?(\d+(?:\.\d+){1,3})\b", texto)
    if m and not m.group(1).startswith(("2024", "2025", "2026", "2027")):
        return f"v{m.group(1)}"
    return None


def limpar_nome_jogo(titulo, fallback):
    if not titulo:
        return fallback
    limpo = re.sub(r"(?i)\bv?\d+(?:\.\d+){1,3}\b.*$", "", titulo)
    limpo = re.sub(r"(?i)\b(mod|apk|menu|download|modyolo|modplays|\.com)\b", "", limpo)
    limpo = re.sub(r"[\(\)\[\]\|\-–—]+", " ", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    return limpo if len(limpo) > 1 else fallback


def eh_link_download_candidato(url):
    if not url or url.startswith(("blob:", "javascript:", "mailto:")):
        return False
    low = url.lower()
    if any(d in low for d in DOMINIOS_IGNORADOS) or "play.google.com" in low:
        return False
    return (
        "dl.modplays.com" in low
        or ("files" in low and "modyolo" in low)
        or low.endswith((".apk", ".xapk", ".zip", ".obb"))
        or ".apk?" in low
    )


def salvar_no_firebase_se_novo(url_origem, link_novo, dados_jogo):
    id_jogo = extrair_id_jogo(url_origem)
    nome_jogo = dados_jogo.get("nome", id_jogo.replace("-", " ").title())
    versao_jogo = dados_jogo.get("versao") or "v1.0.0"

    atuais = buscar_dados_atuais_firebase(id_jogo)
    if atuais.get("link_direto") == link_novo and atuais.get("versao") == versao_jogo:
        print(f"⏩ '{id_jogo}' sem mudança ({versao_jogo}).")
        return id_jogo

    payload = {
        "url_original": url_origem,
        "link_direto": link_novo,
        "nome": nome_jogo,
        "versao": versao_jogo,
        "foto": FOTO_OFICIAL_SITE,
    }
    try:
        r1 = requests.patch(f"{FIREBASE_BASE_URL}/links/{id_jogo}.json", json=payload, timeout=15)
        requests.patch(f"{FIREBASE_BASE_URL}/jogos/{id_jogo}.json", json=payload, timeout=15)
        if r1.status_code == 200:
            print(f"✅ Firebase atualizado: {id_jogo} ({versao_jogo})")
            enviar_notificacao_telegram(nome_jogo, versao_jogo, id_jogo)
            enviar_notificacao_whatsapp(nome_jogo, versao_jogo, id_jogo)
            notificar_google_indexing_api(PAGINA_INICIAL_BLOG)
            if "blogspot.com" in url_origem or "k-404" in url_origem:
                notificar_google_indexing_api(url_origem)
    except Exception as e:
        print(f"❌ Erro Firebase: {e}")
    return id_jogo


def extrair_link_direto(url_alvo):
    print(f"🔎 Iniciando extração: {url_alvo}")
    id_fallback = extrair_id_jogo(url_alvo).replace("-", " ").title()
    dados_jogo = {"nome": id_fallback, "versao": "", "foto": FOTO_OFICIAL_SITE}
    candidatos = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
            viewport={"width": 390, "height": 844},
            is_mobile=True,
            has_touch=True,
            locale="pt-BR",
            accept_downloads=True,
        )
        page = context.new_page()
        if stealth_sync:
            stealth_sync(page)
        page.set_default_timeout(25000)

        def on_request(req):
            if eh_link_download_candidato(req.url) and req.url not in candidatos:
                candidatos.append(req.url)

        def on_download(dl):
            if dl.url and dl.url not in candidatos:
                candidatos.append(dl.url)

        page.on("request", on_request)
        page.on("download", on_download)

        try:
            page.goto(url_alvo, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)

            titulo = page.locator("h1").first.inner_text().strip() if page.locator("h1").count() else page.title()
            dados_jogo["nome"] = limpar_nome_jogo(titulo, id_fallback)
            ver = extrair_versao(titulo) or extrair_versao(page.content()[:4000])
            if ver:
                dados_jogo["versao"] = ver

            url_atual = page.url.rstrip("/")
            ja_esta_no_final = bool(re.search(r"/download/\d+$", url_atual))

            if ja_esta_no_final:
                # Se já mandou .../download/0 ou .../download/1, só espera carregar o link final
                page.wait_for_timeout(6000)
            else:
                if not url_atual.endswith("/download"):
                    dl_link = page.locator("a[href*='/download']").first
                    if dl_link.count():
                        href = urljoin(page.url, dl_link.get_attribute("href") or "")
                        page.goto(href, wait_until="domcontentloaded", timeout=45000)
                        page.wait_for_timeout(2500)

                texto_dl = page.locator("body").inner_text()[:2500]
                ver_dl = extrair_versao(texto_dl)
                if ver_dl:
                    dados_jogo["versao"] = ver_dl

                sub_links = page.locator("a[href*='/download/']").all()
                if sub_links:
                    alvo_sub = urljoin(page.url, sub_links[0].get_attribute("href") or "")
                    page.goto(alvo_sub, wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(6000)

            for h in page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)"):
                if eh_link_download_candidato(h) and h not in candidatos:
                    candidatos.append(h)

            if not dados_jogo["versao"]:
                dados_jogo["versao"] = (
                    extrair_versao(candidatos[0] if candidatos else "")
                    or extrair_versao(url_alvo)
                    or "v1.0.0"
                )

            print(f"🎯 URL final: {page.url} | Jogo: '{dados_jogo['nome']}' | Versão: '{dados_jogo['versao']}'")
            print(f"📦 Candidatos encontrados: {len(candidatos)}")
        except Exception as e:
            print(f"⚠️ Erro na extração: {e}")
        finally:
            browser.close()

    link_final = candidatos[0] if candidatos else None
    return link_final, dados_jogo


def salvar_url_na_lista(url):
    arquivo = "jogos.txt"
    existentes = set()
    if os.path.exists(arquivo):
        with open(arquivo, "r", encoding="utf-8") as f:
            existentes = {line.strip() for line in f if line.strip()}
    if url not in existentes:
        with open(arquivo, "a", encoding="utf-8") as f:
            f.write(f"{url}\n")


def processar_jogo(url_alvo):
    print("\n" + "=" * 50)
    link, dados_jogo = extrair_link_direto(url_alvo)
    if link:
        id_jogo = salvar_no_firebase_se_novo(url_alvo, link, dados_jogo)
        salvar_url_na_lista(url_alvo)
        print(f"LINK_ENCONTRADO:{URL_WORKER}?id={id_jogo}")
    else:
        print(f"❌ Sem link direto para: {url_alvo} (versão detectada: {dados_jogo.get('versao') or 'nenhuma'})")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].startswith("http"):
        processar_jogo(sys.argv[1])
    elif os.path.exists("jogos.txt"):
        with open("jogos.txt", "r", encoding="utf-8") as f:
            urls = [ln.strip() for ln in f if ln.strip()]
        for u in urls:
            processar_jogo(u)
    else:
        print("⚠️ Sem jogos.txt e sem URL passada.")
