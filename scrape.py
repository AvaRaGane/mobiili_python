import html
import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

MIN_DISCOUNT_SAVE = int(os.getenv("MIN_DISCOUNT", "50"))
ALERT_MIN_DISCOUNT = int(os.getenv("ALERT_MIN_DISCOUNT", "75"))
MAX_PAGES_KARKKAINEN = int(os.getenv("MAX_PAGES_KARKKAINEN", "25"))
PAGES_URL = os.getenv("PAGES_URL", "https://avaragane.github.io/mobiili_python/")

NTFY_TOPIC = os.getenv("NTFY_TOPIC", "").strip()
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
NOTIFIED_FILE = "notified.json"
DEALS_FILE = "deals.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fi-FI,fi;q=0.9,en;q=0.8",
}

SAASTOKUOPPA_SECTIONS = {
    2: "autoilu-ja-koneet",
    3: "tyokalut",
    4: "rakentaminen-ja-remontointi",
    5: "piha-ja-puutarha",
    6: "koti-ja-sisustus",
    7: "kodintekniikka",
    8: "vapaa-aika",
    9: "vaatteet",
    10: "kauneus-ja-terveys",
    11: "elintarvike",
}

SAASTOKUOPPA_CATEGORY_MAP = {
    2: "Auto & moto",
    3: "Työkalut & rakentaminen",
    4: "Työkalut & rakentaminen",
    5: "Piha & puutarha",
    6: "Koti & sisustus",
    7: "Elektroniikka",
    8: "Vapaa-aika & urheilu",
    9: "Vaatteet & kengät",
    10: "Kauneus & terveys",
    11: "Elintarvikkeet",
}

CATEGORY_RULES = [
    (
        "Lapset & vauvat",
        r"vaippa|vaipat|housuvaip|teippivaip|pampers|libero|huggies|dodot|tuttipullo|\btutti\b|rintapumppu|vauvan|lastenrattaat|turvaistuin|hoitolaukku|puhdistuspyyhe|vauvapyyh",
    ),
    (
        "Lelut & pelit",
        r"lego|barbie|pehmolelu|nukke|leikki|palapeli|lautapeli|\blelu|nerf|brio|plasto|hot wheels|pokemon|playstation|xbox|nintendo|ps4|ps5|peliohjain",
    ),
    (
        "Auto & moto",
        r"rengas|vanne|kypärä|ajotakki|ajohousu|ajokenkä|ajohanska|crossi|mopo|moottoripyörä|skootteri|mönkijä|moottorikelkka|sylinteri|kaasutin|mäntä|ratas|jarru|iskunvaimennin|kytkin|sytytystulppa|suutin|moottoriöljy|hydrauliöljy|autolaturi|istuinlämmit|lisävalo|invertteri|akkulaturi|apukäynnist|autoshampoo|tuulilasi|pyyhkijä|peräkärry|vetokoukku|defa|calix|michelin|pirelli|dunlop|metzeler|dell.?orto|polini|malossi|stage6|\bngk\b|motul|castrol|\bmobil\b|\bklan\b|nexx|alpinestars",
    ),
    (
        "Työkalut & rakentaminen",
        r"porakone|poravasara|akkupora|kulmahioma|hiomakone|sirkkeli|pistosaha|puukkosaha|moottorisaha|ketjusaha|naulain|kompressori|hitsaus|plasma|hylsysarja|ruuvimeisseli|jakoavain|momenttiavain|työkalu|poranterä|sahanterä|reikäsaha|teräketju|tikkaat|rakennusteline|silikoni|uretaani|pikaliima|ruuvi|mutteri|automaali|seinämaali|pohjamaali|kattomaali|lakka|työhousu|työtakki|työhaalari|riipputasku|turvakenkä|suojakäsine|työvalo|otsalamppu|taskulamppu|aggregaatti|painepesuri|teollisuusimuri|tunkki|vinssi|kuormaliina|makita|dewalt|bosch|milwaukee|ryobi|einhell|jonköping|robota|bahco|hikoki",
    ),
    (
        "Elektroniikka",
        r"puhelin|tabletti|tietokone|läppäri|näyttö|monitori|näppäimistö|\bhiiri\b|kuulok|kaiutin|televisio|\btv\b|kamera|laturi|kaapeli|\busb\b|\bhdmi\b|adapteri|virtapankki|reititin|kovalevy|\bssd\b|muistikortti|paristo|imuri|kahvinkeitin|vedenkeitin|mikroaaltouuni|leivänpaahdin|tehosekoitin|vatkain|airfryer|vaatehöyrystin|silitysrauta|partakone|hiustenkuiv|suoristus|sähköhammasharja|radio|älykello|panssarilasi|suojakuori|lompakkolaukku|värikasetti|mustepatruuna|tulostin|tietoturvasuoja|samsung|apple|iphone|ipad|\bjbl\b|sony|philips|braun|garmin|polar|logitech|lenovo|asus|acer|duracell|xerox|kensington",
    ),
    (
        "Piha & puutarha",
        r"puutarha|ruohonleikkuri|trimmeri|pensasleikkuri|lehtipuhallin|oksasilppuri|halkomakone|klapi|lumikola|lumilapio|lannoite|siemen|rikkakasv|roundup|grilli|savustin|terassi|paviljonki|uppopumppu|vesiautomaatti|kastelu|puutarhaletku|hyttys|linnunruoka|koiran|kissan|lemmik",
    ),
    (
        "Vapaa-aika & urheilu",
        r"retki|teltta|makuupussi|makuualusta|termos|puukko|reppu|rinkka|kalastus|vaappu|jigi|virveli|pilkki|kaira|vene|köysi|ankkuri|polkupyörä|pyöräily|suksi|lumikenkä|pulkka|potkukelkka|rattikelkka|luistin|kuntoilu|jooga|käsipaino|kahvakuula|niskakeinu|metsästys|kiikari|kompassi|rapala|trangia",
    ),
    (
        "Kauneus & terveys",
        r"hajuvesi|parfum|\bedp\b|\bedt\b|body mist|vartalosuihke|shampoo|hoitoaine|hius|meikki|huulipuna|ripsiväri|kynsilakka|kasvovoide|seerumi|kasvonaamio|kosteusvoide|deodorantti|saippua|suihkugeeli|kosteuspyyhe|hammastahna|suuvesi|vitamiini|kollageeni|magnesium|ravintolisä|laastari|desinfioi|parran|l300|biozell|lumene|nivea|loreal|essence|savett",
    ),
    (
        "Vaatteet & kengät",
        r"paita|pusero|tunika|mekko|\bhame\b|housut|farkut|takki|liivi|huppari|neule|villapaita|sukka|sukat|alusasu|bokseri|kenkä|kengät|lenkkari|saapas|sandaali|pipo|lippalakki|hattu|huivi|käsine|hanskat|laukku|lompakko|\bvyö\b|aurinkolasit|toppaliivi|\btee\b|t-shirt|hoodie|jacket|shirt|cap\b",
    ),
    (
        "Koti & sisustus",
        r"lakana|pussilakana|tyynyliina|peitto|tyyny|viltti|matto|verho|pyyhe|paistinpannu|paistinlasta|paistimittari|kattila|lautanen|muki|\blasi\b|veitsi|haarukka|lusikka|juustohöylä|maustemylly|muotti|pakastus|säilytys|\bkori\b|henkari|valaisin|lamppu|kynttilä|maljakko|peili|tuoli|pöytä|hylly|kaappi|siivous|moppi|harja|pesuaine|astianpesu|pyykinpesu|wc-paperi|talouspaperi|jäteastia|sauna|kiuas|luhta|marimekko|vallila|iittala|arabia|fanni k|4living|\bsini\b",
    ),
    (
        "Elintarvikkeet",
        r"\bhillo\b|hillot\b|marmeladi|grillimakkara|lauantaimakkara|lenkkimakkara|metwursti|salami|nakki|\blaku(?:t|ja|pussi)?\b|lakritsi|karkki|makeinen|makeiset|suklaa|sipsi|perunalastu|pähkinä|\bkahvi\b|suodatinkahvi|papukahvi|pikakahvi|teepussi|irtotee|yrttitee|vihreä tee|musta tee|jäätee|\bmehu\b|pillimehu|tuoremehu|täysmehu|mehutiiviste|limsa|virvoitusjuoma|energiajuoma|urheilujuoma|\bkeksi\b|\bkeksit\b|täytekeksi|kaurakeksi|salaatinkastike|ketsuppi|sinappi|majoneesi|mausteseos|pastilli|purukumi|elintarvike|kylmäsavu|savupaisti|palvipaisti|\bkinkku\b|\bjuusto\b|proteiinipatukka|säilyke|tonnikala|pasta|oliiviöljy",
    ),
]

MOTO_EXCLUDE_CATEGORIES = {
    "Elintarvikkeet",
    "Koti & sisustus",
    "Piha & puutarha",
    "Kauneus & terveys",
    "Lapset & vauvat",
}

WOOCOMMERCE_SHOPS = [
    {
        "name": "EMC24",
        "base_url": "https://www.emc24.fi",
        "outlet_fallback": "https://www.emc24.fi/tuote-osasto/outlet/page/{page}/",
        "default_category": "Auto & moto",
        "exclude_categories": MOTO_EXCLUDE_CATEGORIES,
    },
    {
        "name": "Moposport",
        "base_url": "https://moposport.fi",
        "outlet_fallback": None,
        "default_category": "Auto & moto",
        "exclude_categories": MOTO_EXCLUDE_CATEGORIES,
    },
]


def clean_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


def clean_text(text: str) -> str:
    return html.unescape(text or "").strip()


def parse_price(text: str) -> float:
    if not text:
        return 0.0
    m = re.search(r"(\d[\d\s]*[.,]\d{2}|\d[\d\s]*)", text.replace("\xa0", " "))
    if not m:
        return 0.0
    val = m.group(1).replace(" ", "").replace(",", ".")
    try:
        return float(val)
    except ValueError:
        return 0.0


def classify_category(
    name: str,
    extra_text: str = "",
    default: str = "Muut",
    exclude: set[str] | None = None,
) -> str:
    haystack = f"{name} {extra_text}".lower()
    for cat_name, pattern in CATEGORY_RULES:
        if exclude and cat_name in exclude:
            continue
        if re.search(pattern, haystack):
            return cat_name
    return default


def load_previous_first_seen() -> dict[str, str]:
    if not os.path.exists(DEALS_FILE):
        return {}
    try:
        with open(DEALS_FILE, "r", encoding="utf-8") as f:
            old = json.load(f)
        fallback_ts = old.get("updated_at") or ""
        seen_map = {}
        for item in old.get("items") or []:
            link = item.get("link")
            ts = item.get("first_seen") or fallback_ts
            if link and ts:
                seen_map[link] = ts
        return seen_map
    except Exception as e:
        print(f"[first_seen] Vanhan deals.json luku epäonnistui: {e}")
        return {}


def scrape_saastokuoppa() -> list[dict]:
    items = []
    seen = set()
    page = 1

    while page <= 20:
        url = (
            "https://www.saastokuoppa.fi/backend/api/v1/products"
            f"?inStock=0&page={page}&orderBy=DISCOUNT&order=DESC"
            "&hasCampaign=1&excludeContent=1&optimizeResponse=1&lang=fi"
        )
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            if r.status_code != 200:
                print(f"[Säästökuoppa] HTTP {r.status_code} sivulla {page}")
                break
            payload = r.json()
            data = payload.get("data") or []
            if not data:
                break

            reached_cutoff = False
            for p in data:
                price_info = p.get("price_info") or {}
                sale = float((price_info.get("price") or {}).get("with_tax") or 0)
                reg = float((price_info.get("normal_price") or {}).get("with_tax") or 0)
                disc_raw = price_info.get("discount_percentage")

                if disc_raw is not None:
                    disc = round(float(disc_raw))
                elif reg > 0 and 0 < sale < reg:
                    disc = round((1 - sale / reg) * 100)
                else:
                    disc = 0

                if disc < MIN_DISCOUNT_SAVE:
                    reached_cutoff = True
                    continue

                pid = str(p.get("id") or "").strip()
                slug = str(p.get("slug") or "").strip()
                if not slug or not pid:
                    continue

                sec_id = p.get("main_section_id")
                section_slug = SAASTOKUOPPA_SECTIONS.get(sec_id, "tuote")
                link = f"https://www.saastokuoppa.fi/{section_slug}/{slug}/p/{pid}/"

                if link in seen or sale <= 0:
                    continue
                seen.add(link)

                name = clean_text(p.get("name"))
                model = clean_text(p.get("model"))
                if model and model.lower() not in name.lower():
                    name = f"{name} {model}".strip()

                main_cat_id = str(p.get("main_category_id") or "")
                if main_cat_id.startswith("67"):
                    category = "Lelut & pelit"
                elif sec_id in SAASTOKUOPPA_CATEGORY_MAP:
                    category = SAASTOKUOPPA_CATEGORY_MAP[sec_id]
                else:
                    category = classify_category(name)

                imgs = p.get("images") or []
                img_path = ""
                if imgs:
                    sizes = imgs[0].get("sizes") or {}
                    img_path = sizes.get("medium") or sizes.get("small") or sizes.get("large") or ""
                img = urljoin("https://www.saastokuoppa.fi", img_path) if img_path else ""

                items.append({
                    "shop": "Säästökuoppa",
                    "category": category,
                    "name": name[:140],
                    "disc": disc,
                    "sale": round(sale, 2),
                    "reg": round(reg, 2),
                    "inStock": bool(p.get("available_online")),
                    "link": link,
                    "img": img,
                })

            last_page = int(payload.get("last_page") or page)
            if reached_cutoff or page >= last_page:
                break
            page += 1
            time.sleep(0.25)
        except Exception as e:
            print(f"[Säästökuoppa] Virhe sivulla {page}: {e}")
            break

    print(f"[Säästökuoppa] API valmis: {len(items)} tuotetta")
    return items


def scrape_woocommerce_shop(cfg: dict) -> list[dict]:
    shop = cfg["name"]
    base_url = cfg["base_url"].rstrip("/")
    default_cat = cfg.get("default_category", "Muut")
    exclude_cats = cfg.get("exclude_categories")
    items = []
    seen = set()

    page = 1
    api_ok = False
    while page <= 80:
        url = (
            f"{base_url}/wp-json/wc/store/v1/products"
            f"?on_sale=true&per_page=100&page={page}"
        )
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            if r.status_code != 200:
                if page == 1:
                    print(f"[{shop} API] HTTP {r.status_code} – rajapinta ei avoinna.")
                break
            data = r.json()
            if not isinstance(data, list) or not data:
                api_ok = True
                break
            api_ok = True
            for p in data:
                prices = p.get("prices") or {}
                minor = 10 ** int(prices.get("currency_minor_unit", 2))
                reg = int(prices.get("regular_price") or 0) / minor
                sale = int(prices.get("sale_price") or prices.get("price") or 0) / minor
                if reg > 0 and 0 < sale < reg:
                    disc = round((1 - sale / reg) * 100)
                    link = clean_url(p.get("permalink", ""))
                    if disc >= MIN_DISCOUNT_SAVE and link and link not in seen:
                        seen.add(link)
                        name = clean_text(p.get("name"))
                        raw_cats = " ".join(
                            clean_text(c.get("name"))
                            for c in (p.get("categories") or [])
                            if isinstance(c, dict)
                        )
                        category = classify_category(
                            name, raw_cats, default=default_cat, exclude=exclude_cats
                        )
                        imgs = p.get("images") or []
                        items.append({
                            "shop": shop,
                            "category": category,
                            "name": name,
                            "disc": disc,
                            "sale": round(sale, 2),
                            "reg": round(reg, 2),
                            "inStock": bool(p.get("is_in_stock", True)),
                            "link": link,
                            "img": (imgs[0].get("thumbnail") or imgs[0].get("src", "")) if imgs else "",
                        })
            if len(data) < 100:
                break
            page += 1
            time.sleep(0.25)
        except Exception as e:
            print(f"[{shop} API] Virhe sivulla {page}: {e}")
            break

    if api_ok:
        print(f"[{shop}] API valmis: {len(items)} tuotetta")
        return items

    fallback = cfg.get("outlet_fallback")
    if not fallback:
        return items

    print(f"[{shop}] Siirrytään Outlet HTML -hakuun...")
    for p_num in range(1, 50):
        url = fallback.format(page=p_num)
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            if r.status_code == 404:
                break
            soup = BeautifulSoup(r.text, "html.parser")
            cards = soup.select("li.product")
            if not cards:
                break
            for card in cards:
                badge = card.select_one(".onsale, .badge")
                del_el = card.select_one("del")
                ins_el = card.select_one("ins")
                reg = parse_price(del_el.get_text(" ", strip=True) if del_el else "")
                sale = parse_price(ins_el.get_text(" ", strip=True) if ins_el else "")
                disc = 0
                if reg > 0 and 0 < sale < reg:
                    disc = round((1 - sale / reg) * 100)
                elif badge:
                    m = re.search(r"-(\d+)\s*%", badge.get_text(" ", strip=True))
                    if m:
                        disc = int(m.group(1))
                if disc < MIN_DISCOUNT_SAVE:
                    continue
                link_el = card.select_one("a[href]")
                title_el = card.select_one("h2, .woocommerce-loop-product__title")
                img_el = card.select_one("img")
                link = clean_url(link_el["href"]) if link_el else ""
                if not link or link in seen:
                    continue
                seen.add(link)
                name = clean_text(title_el.get_text(strip=True) if title_el else "")
                items.append({
                    "shop": shop,
                    "category": classify_category(name, default=default_cat, exclude=exclude_cats),
                    "name": name,
                    "disc": disc,
                    "sale": round(sale, 2),
                    "reg": round(reg, 2),
                    "inStock": "outofstock" not in " ".join(card.get("class", [])),
                    "link": link,
                    "img": (img_el.get("data-src") or img_el.get("src") or "") if img_el else "",
                })
            time.sleep(0.3)
        except Exception as e:
            print(f"[{shop} HTML] Virhe sivulla {p_num}: {e}")
            break

    print(f"[{shop}] HTML valmis: {len(items)} tuotetta")
    return items


def extract_cards_from_page(page, link_selector: str) -> list[dict]:
    return page.evaluate(
        """(sel) => {
            const results = [];
            const anchors = Array.from(document.querySelectorAll(sel));
            const cardSet = new Set();

            const hasPrice = (t) => t.includes('€') || t.includes('EUR') || t.includes(',-');
            const isBadTitle = (s) => {
                const t = (s || '').trim();
                if (!t || t.length < 3) return true;
                if (/^(?:-\\s*\\d+\\s*%|lisää|loppuunmyyty|uusi tuote|avattu pakkaus|kunnostettu|vaurioitunut pakkaus|vahingoittunut pakkaus|kosmeettinen vika|myydyimmät|uutuus|loppu|sold out)$/i.test(t)) return true;
                if (/^[\\d\\s.,€-]+$/.test(t)) return true;
                return false;
            };

            for (const a of anchors) {
                let card = a.closest('article, li, [class*="product"], [class*="Product"], [class*="card"], [class*="Card"], [class*="item"], [class*="Item"]');
                if (!card || !hasPrice(card.innerText || '')) {
                    let el = a.parentElement;
                    for (let depth = 0; depth < 5 && el && el !== document.body; depth++) {
                        if (hasPrice(el.innerText || '')) {
                            const uniqHrefs = new Set(Array.from(el.querySelectorAll(sel)).map(x => x.href));
                            if (uniqHrefs.size === 1) {
                                card = el;
                            }
                            break;
                        }
                        el = el.parentElement;
                    }
                }

                if (!card || cardSet.has(card)) continue;
                const text = (card.innerText || '').trim();
                if (!hasPrice(text)) continue;
                cardSet.add(card);

                const href = a.href || '';
                const imgEl = card.querySelector('img');
                const img = imgEl ? (imgEl.currentSrc || imgEl.src || imgEl.getAttribute('data-src') || '') : '';

                let name = '';
                const titleEl = card.querySelector('h2, h3, h4, [class*="name"], [class*="Name"], [class*="title"], [class*="Title"]');
                if (titleEl && !isBadTitle(titleEl.innerText)) {
                    name = titleEl.innerText.trim();
                }
                if (!name) {
                    const candidates = [
                        a.getAttribute('title'),
             
