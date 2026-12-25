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
MAX_PAGES_PRISMA = int(os.getenv("MAX_PAGES_PRISMA", "15"))
MAX_PAGES_HINTAKAARI = int(os.getenv("MAX_PAGES_HINTAKAARI", "25"))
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
        r"vaippa|vaipat|housuvaip|teippivaip|pampers|libero|huggies|dodot|tuttipullo|\btutti\b|rintapumppu|vauvan|vauvojen|lastenrattaat|turvaistuin|hoitolaukku|puhdistuspyyhe|vauvapyyh",
    ),
    (
        "Lelut & pelit",
        r"lego|barbie|pehmolelu|nukke|leikki|palapeli|lautapeli|\blelu|nerf|brio|plasto|hot wheels|pokemon|playstation|xbox|nintendo|ps4|ps5|peliohjain",
    ),
    (
        "Auto & moto",
        r"rengas|vanne|kypärä|ajotakki|ajohousu|ajokenkä|ajohanska|crossi|mopo|moottoripyörä|skootteri|mönkijä|moottorikelkka|sylinteri|kaasutin|mäntä|ratas|jarru|iskunvaimennin|kytkin|sytytystulppa|suutin|moottoriöljy|hydrauliöljy|lasinpesuneste|jäähdytinneste|autolaturi|istuinlämmit|lisävalo|invertteri|akkulaturi|apukäynnist|autoshampoo|tuulilasi|pyyhkijä|peräkärry|vetokoukku|parkkikiekko|automotive|defa|calix|michelin|pirelli|dunlop|metzeler|dell.?orto|polini|malossi|stage6|\bngk\b|motul|motox|castrol|\bmobil\b|\bklan\b|nexx|alpinestars",
    ),
    (
        "Työkalut & rakentaminen",
        r"porakone|poravasara|akkupora|kulmahioma|hiomakone|sirkkeli|pistosaha|puukkosaha|moottorisaha|ketjusaha|naulain|kompressori|hitsaus|plasma|hylsysarja|ruuvimeisseli|jakoavain|momenttiavain|vasara|kirves|työkalu|poranterä|sahanterä|reikäsaha|teräketju|tikkaat|rakennusteline|silikoni|uretaani|pikaliima|pakkausteippi|maalarinteippi|ilmastointiteippi|ruuvi|mutteri|automaali|seinämaali|pohjamaali|kattomaali|lakka|työhousu|työtakki|työhaalari|riipputasku|turvakenkä|suojakäsine|työvalo|otsalamppu|otsavalaisin|taskulamppu|aggregaatti|painepesuri|teollisuusimuri|tunkki|vinssi|kuormaliina|makita|dewalt|bosch|milwaukee|ryobi|einhell|jonköping|robota|bahco|hikoki|fiskars",
    ),
    (
        "Elektroniikka",
        r"puhelin|tabletti|tietokone|läppäri|näyttö|monitori|näppäimistö|\bhiiri\b|kuulok|kaiutin|soundbar|televisio|\btv\b|oled|qled|kamera|laturi|kaapeli|\busb\b|\bhdmi\b|adapteri|virtapankki|reititin|mesh|kovalevy|\bssd\b|muistikortti|paristo|palovaroitin|imuri|robotti-imuri|kahvinkeitin|vedenkeitin|mikroaaltouuni|leivänpaahdin|tehosekoitin|vatkain|airfryer|jääkaappi|pakastin|pesukone|kuivausrumpu|liesi|uuni|vaatehöyrystin|silitysrauta|partakone|hiustenkuiv|suoristus|sähköhammasharja|radio|älykello|panssarilasi|suojakuori|lompakkolaukku|lompakkokotelo|värikasetti|mustepatruuna|tulostin|tietoturvasuoja|samsung|apple|iphone|ipad|\bjbl\b|sony|philips|braun|garmin|polar|logitech|lenovo|asus|acer|duracell|xerox|kensington|electrolux|miele|siemens|whirlpool|\blg\b|\bpoint\b|tp-link|vivanco",
    ),
    (
        "Piha & puutarha",
        r"puutarha|ruohonleikkuri|trimmeri|pensasleikkuri|lehtipuhallin|oksasilppuri|halkomakone|klapi|lumikola|lumilapio|lannoite|siemen|rikkakasv|roundup|grilli|savustin|terassi|paviljonki|uppopumppu|vesiautomaatti|kastelu|puutarhaletku|hyttys|linnunruoka|koiran|kissan|lemmik|mtx garden",
    ),
    (
        "Vapaa-aika & urheilu",
        r"retki|teltta|makuupussi|makuualusta|termos|puukko|reppu|rinkka|kalastus|kalastajan|vaappu|jigi|virveli|pilkki|kaira|vene|köysi|ankkuri|polkupyörä|pyöräily|suksi|lumikenkä|pulkka|potkukelkka|rattikelkka|luistin|kuntoilu|jooga|käsipaino|kahvakuula|niskakeinu|metsästys|kiikari|kompassi|varpaanlämmitin|kädenlämmitin|sytytyspuss|rapala|westin|trangia",
    ),
    (
        "Kauneus & terveys",
        r"hajuvesi|parfum|\bedp\b|\bedt\b|body mist|vartalosuihke|shampoo|hoitoaine|hius|meikki|huulipuna|ripsiväri|kynsilakka|kasvovoide|seerumi|kasvonaamio|kosteusvoide|deodorantti|saippua|suihkugeeli|kosteuspyyhe|hammastahna|suuvesi|vitamiini|kollageeni|magnesium|ravintolisä|laastari|desinfioi|parran|epilaattori|l300|biozell|lumene|nivea|loreal|essence|savett",
    ),
    (
        "Vaatteet & kengät",
        r"paita|pusero|tunika|mekko|\bhame\b|housut|alushousu|farkut|takki|liivi|huppari|neule|villapaita|pyjama|yöpuku|sukka|sukat|alusasu|bokseri|kenkä|kengät|lenkkari|saapas|saappaat|talvisaap|sandaali|kuoma|pipo|lippalakki|hattu|huivi|käsine|hanskat|laukku|lompakko|\bvyö\b|aurinkolasit|toppaliivi|\btee\b|t-shirt|hoodie|jacket|shirt|cap\b",
    ),
    (
        "Koti & sisustus",
        r"lakana|pussilakana|tyynyliina|peitto|tyyny|viltti|matto|verho|pyyhe|paistinpannu|paistinlasta|paistimittari|kattila|lautanen|muki|\blasi\b|cocktailsetti|veitsi|haarukka|lusikka|juustohöylä|maustemylly|muotti|pakastus|säilytys|\bkori\b|henkari|valaisin|lamppu|kynttilä|maljakko|peili|tuoli|pöytä|hylly|kaappi|siivous|moppi|harja|pesuaine|astianpesu|pyykinpesu|wc-paperi|talouspaperi|jäteastia|sauna|kiuas|luhta|marimekko|vallila|iittala|arabia|muurla|fanni k|4living|\bsini\b",
    ),
    (
        "Elintarvikkeet",
        r"\bhillo\b|hillot\b|marmeladi|grillimakkara|lauantaimakkara|lenkkimakkara|metwursti|salami|nakki|\blaku(?:t|ja|pussi)?\b|lakritsi|karkki|makeinen|makeiset|suklaa|patukka|tupla\b|kismet\b|dumle\b|pätkis\b|geisha\b|toblerone|marabou|fazer|daim\b|nappirulla|sipsi|perunalastu|pähkinä|\bkahvi\b|suodatinkahvi|papukahvi|pikakahvi|teepussi|irtotee|yrttitee|vihreä tee|musta tee|jäätee|\bmehu\b|pillimehu|tuoremehu|täysmehu|mehutiiviste|limsa|virvoitusjuoma|energiajuoma|urheilujuoma|\bkeksi\b|\bkeksit\b|täytekeksi|kaurakeksi|salaatinkastike|ketsuppi|sinappi|majoneesi|mausteseos|pastilli|purukumi|elintarvike|kylmäsavu|savupaisti|palvipaisti|\bkinkku\b|\bjuusto\b|proteiinipatukka|säilyke|tonnikala|pasta|oliiviöljy",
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
    query = ""
    if "motonet.fi" in parts.netloc.lower() and parts.query:
        m = re.search(r"(?:^|&)product=([^&]+)", parts.query)
        if m:
            query = f"product={m.group(1)}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), query, ""))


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


def parse_power_price(text: str) -> float:
    if not text:
        return 0.0
    s = text.replace("\xa0", " ").strip()
    s = re.sub(r"säästä.*?(?:%|€|eur)", " ", s, flags=re.I)
    s = re.sub(r"(?:€|eur|,-)", "", s, flags=re.I).strip()
    # Yhdistä tuhaterotin (esim. "1 549" -> "1549")
    s = re.sub(r"(\d)\s+(\d{3})(?!\d)", r"\1\2", s)
    # Desimaalit pilkulla/pisteellä tai yläindeksissä välilyönnin/rivinvaihdon jälkeen (esim. "19 90", "19\n90", "19 ,90")
    m = re.match(r"^(\d+)\s*[.,]\s*(\d{2})$", s)
    if not m:
        m = re.match(r"^(\d+)\s+(\d{2})$", s)
    if m:
        return float(f"{m.group(1)}.{m.group(2)}")
    m = re.match(r"^(\d+)$", s)
    if m:
        return float(m.group(1))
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


def dismiss_cookies(page):
    selectors = [
        'button:has-text("Hyväksy kaikki")',
        'button:has-text("Salli kaikki")',
        'button:has-text("Hyväksy")',
        'button:has-text("Accept all")',
    ]
    for sel in selectors:
        try:
            btn = page.locator(sel).first
            if btn.is_visible(timeout=500):
                btn.click(timeout=1000)
                page.wait_for_timeout(400)
                return
        except Exception:
            continue


def enable_outletpc_in_stock_filter(page) -> bool:
    """Aktivoi Outlet PC:n oman 'Vain saatavilla olevat' -suodattimen."""
    try:
        before_url = page.url
        avail_loc = page.get_by_text(re.compile(r"vain\s+saatavilla\s+olevat", re.I)).first
        if not avail_loc.is_visible(timeout=1500):
            for open_sel in (
                'button:has-text("Suodattimet")',
                'button:has-text("Suodata")',
                '[role="button"]:has-text("Suodattimet")',
            ):
                try:
                    btn = page.locator(open_sel).first
                    if btn.is_visible(timeout=500):
                        btn.click(timeout=1500)
                        page.wait_for_timeout(800)
                        break
                except Exception:
                    continue

        clicked = page.evaluate(
            """() => {
                const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                let node;
                while ((node = walker.nextNode())) {
                    if (/vain\\s+saatavilla\\s+olevat/i.test(node.textContent || '')) {
                        let el = node.parentElement;
                        for (let i = 0; i < 4 && el; i++) {
                            const ctrl = el.querySelector('input[type="checkbox"], [role="switch"], [role="checkbox"], button');
                            if (ctrl) {
                                ctrl.click();
                                return true;
                            }
                            el = el.parentElement;
                        }
                        if (node.parentElement) {
                            node.parentElement.click();
                            return true;
                        }
                    }
                }
                return false;
            }"""
        )

        if not clicked:
            print("[Outlet PC] 'Vain saatavilla olevat' -suodatinta ei löytynyt.")
            return False

        page.wait_for_timeout(3000)

        is_checked = page.evaluate(
            """() => {
                const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                let node;
                while ((node = walker.nextNode())) {
                    if (/vain\\s+saatavilla\\s+olevat/i.test(node.textContent || '')) {
                        let el = node.parentElement;
                        for (let i = 0; i < 4 && el; i++) {
                            const inp = el.querySelector('input[type="checkbox"]');
                            if (inp) return !!inp.checked;
                            const sw = el.querySelector('[role="switch"], [role="checkbox"]');
                            if (sw) return sw.getAttribute('aria-checked') === 'true';
                            el = el.parentElement;
                        }
                    }
                }
                return false;
            }"""
        )

        url_changed = page.url != before_url
        active = bool(is_checked or url_changed)
        print(
            f"[Outlet PC] Suodatin 'Vain saatavilla olevat': active={active} "
            f"(checked={is_checked}, url_changed={url_changed}) | URL: {page.url}"
        )
        return active
    except Exception as e:
        print(f"[Outlet PC] Suodattimen aktivointi epäonnistui: {e}")
        return False


def extract_cards_from_page(page, link_selector: str) -> list[dict]:
    return page.evaluate(
        """(sel) => {
            const results = [];
            const anchors = Array.from(document.querySelectorAll(sel));
            const cardSet = new Set();

            const hasPrice = (t) => t.includes('€') || t.includes('EUR') || t.includes(',-') || /\\b\\d+,\\d{2}\\b/.test(t);
            const hasStockCue = (t) =>
                /loppuunmyyty|sold\\s*out|agotado|varastossa|hyllyssä|heti\\s+netistä|toimitus|click\\s*&\\s*collect/i.test(t || '') ||
                /(?:^|\\s)(?:lisää(?:\\s+ostoskoriin)?|osta|add|añadir)(?=\\s|$)/i.test(t || '');
            const normHref = (u) => {
                try {
                    const parsed = new URL(u, location.href);
                    const prod = parsed.searchParams.get('product');
                    return parsed.origin + parsed.pathname.replace(/\\/+$/, '') + (prod ? '?product=' + prod : '');
                } catch {
                    return u || '';
                }
            };
            const isBadTitle = (s) => {
                const t = (s || '').trim();
                if (!t || t.length < 3) return true;
                if (/^(?:ale\\s*-?\\d+\\s*%|ale|-\\s*\\d+\\s*%|tarjous|outlet|varastontyhjennys|varaston-?\\s*tyhjennys|kanta-asiakastarjous|kanta-asiakasetu|kanta-asiakkaille|tallenna|lisää vertailuun|tuoteseloste|tuotekoodi.*|heti\\s+netistä.*|lisää|lisää ostoskoriin|katso tuote|loppuunmyyty|agotado|uusi tuote|avattu pakkaus|kunnostettu|vaurioitunut pakkaus|vahingoittunut pakkaus|kosmeettinen vika|myydyimmät|uutuus|loppu|sold out|click\\s*&\\s*collect.*|varastossa.*|säästä.*|alk\\.?\\s*\\d.*)$/i.test(t)) return true;
                if (/^[★☆\\s]*\\d+(?:[.,]\\d+)?\\s*\\/\\s*5(?:\\s*\\(\\d+\\))?$/.test(t)) return true;
                if (/^\\(\\d+\\)$/.test(t)) return true;
                if (/^[\\d\\s.,€-]+$/.test(t)) return true;
                return false;
            };

            for (const a of anchors) {
                let card = a.closest('pwr-product-item, pwr-product-item-v2, article, li, [class*="product-item"], [class*="ProductItem"], [class*="product"], [class*="Product"], [class*="card"], [class*="Card"], [class*="item"], [class*="Item"]');
                if (!card || !hasPrice(card.innerText || '')) {
                    let el = a.parentElement;
                    for (let depth = 0; depth < 8 && el && el !== document.body; depth++) {
                        if (hasPrice(el.innerText || '')) {
                            const uniqHrefs = new Set(Array.from(el.querySelectorAll(sel)).map(x => normHref(x.href)));
                            if (uniqHrefs.size === 1) {
                                card = el;
                            }
                            break;
                        }
                        el = el.parentElement;
                    }
                }

                if (card && !hasStockCue(card.innerText || '')) {
                    let parent = card.parentElement;
                    for (let step = 0; step < 6 && parent && !['BODY', 'HTML', 'MAIN', 'UL', 'OL'].includes(parent.tagName); step++) {
                        const uniqHrefs = new Set(Array.from(parent.querySelectorAll(sel)).map(x => normHref(x.href)));
                        const parentText = (parent.innerText || '').trim();
                        if (uniqHrefs.size !== 1 || parentText.length > 1500) break;
                        card = parent;
                        if (hasStockCue(parentText)) break;
                        parent = parent.parentElement;
                    }
                }

                if (!card || cardSet.has(card)) continue;
                const text = (card.innerText || '').trim();
                if (!hasPrice(text)) continue;
                cardSet.add(card);

                const href = a.href || '';
                const imgEl = card.querySelector('img');
                const img = imgEl ? (imgEl.currentSrc || imgEl.src || imgEl.getAttribute('data-src') || '') : '';

                const pwrPriceEl = card.querySelector('pwr-price');
                const domPrice = pwrPriceEl ? (pwrPriceEl.innerText || '').trim() : '';

                const btns = Array.from(card.querySelectorAll('button, input[type="submit"], [role="button"]'));
                const btnTexts = btns
                    .map(b => ((b.innerText || b.value || b.textContent || '').replace(/\\s+/g, ' ').trim()))
                    .filter(Boolean);

                const soldOutBtn = btns.find(b => {
                    const bt = (b.innerText || b.value || b.textContent || '').trim();
                    const ba = (b.getAttribute('aria-label') || '').trim();
                    return /loppuunmyyty|sold\\s*out|agotado|ei\\s+saatavilla/i.test(bt) ||
                           /loppuunmyyty|sold\\s*out|agotado|ei\\s+saatavilla/i.test(ba);
                });
                const cartBtn = btns.find(b => {
                    const bt = (b.innerText || b.value || b.textContent || '').replace(/\\s+/g, ' ').trim();
                    const ba = (b.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim();
                    return /^(?:lisää|osta|add|añadir)$/i.test(bt) ||
                           /lisää\\s+ostoskoriin|add\\s+to\\s+cart|añadir\\s+al\\s+carrito/i.test(bt) ||
                           /^(?:lisää|osta|add|añadir)$/i.test(ba) ||
                           /lisää\\s+ostoskoriin|add\\s+to\\s+cart|añadir/i.test(ba);
                });

                let canAddToCart = null;
                if (soldOutBtn) {
                    canAddToCart = false;
                } else if (cartBtn) {
                    canAddToCart = !cartBtn.disabled && cartBtn.getAttribute('aria-disabled') !== 'true';
                }

                let name = '';
                const headingEl = card.querySelector('h2, h3, h4');
                if (headingEl && !isBadTitle(headingEl.innerText)) {
                    name = headingEl.innerText.trim();
                }
                if (!name) {
                    const nameEls = Array.from(card.querySelectorAll('[class*="name"], [class*="Name"], [class*="title"], [class*="Title"]'));
                    for (const el of nameEls) {
                        const cls = String(el.className || '').toLowerCase();
                        if (cls.includes('brand') || cls.includes('manufacturer')) continue;
                        if (!isBadTitle(el.innerText)) {
                            name = el.innerText.trim();
                            break;
                        }
                    }
                }
                if (!name) {
                    const candidates = [
                        a.getAttribute('title'),
                        a.innerText,
                        imgEl ? imgEl.getAttribute('alt') : '',
                        ...text.split('\\n'),
                    ];
                    for (const c of candidates) {
                        if (!c) continue;
                        for (const line of c.split('\\n')) {
                            if (!isBadTitle(line)) {
                                name = line.trim();
                                break;
                            }
                        }
                        if (name) break;
                    }
                }

                results.push({ href, name, img, text, canAddToCart, domPrice, btnTexts });
            }
            return results;
        }""",
        link_selector,
    )


def extract_prices_from_text(price_text: str) -> list[float]:
    price_matches = re.findall(r"(\d[\d\s]*[.,]\d{2})\s*€|(\d[\d\s]*)\s*(?:€|,-)", price_text)
    prices = []
    for m1, m2 in price_matches:
        val = parse_price(m1 or m2)
        if val > 0:
            prices.append(val)

    if len(prices) < 2:
        bare_matches = re.findall(
            r"(?<!\d)(\d{1,4},\d{2})(?!\s*(?:l\b|ml\b|dl\b|kg\b|g\b|m\b|cm\b|mm\b|v\b|w\b|a\b|ah\b|bar\b|kpl\b|%))",
            price_text,
            flags=re.I,
        )
        for bm in bare_matches:
            val = parse_price(bm)
            if val > 0:
                prices.append(val)

    return sorted(set(prices))


def parse_extracted_items(
    extracted: list[dict],
    shop_name: str,
    base_domain: str,
    seen_links: set,
    seen_names: set,
    default_category: str = "Muut",
    force_category: bool = False,
    assume_in_stock: bool = False,
) -> list[dict]:
    found = []
    unit_words = r"(?:kpl|pkt|paketti|pakettia|pr|paria|plo|pulloa|tlk|tölkkiä|rll|rullaa|pss|pussia|rasiaa|ltk)"

    for raw in extracted:
        link = clean_url(urljoin(base_domain, raw["href"]))
        name = clean_text(raw["name"])[:140]
        name_key = name.lower()

        if not name or not link or link in seen_links or name_key in seen_names:
            continue
        if "lahjakortti" in link.lower() or "lahjakortti" in name_key:
            continue

        text = raw["text"].replace("\xa0", " ")
        price_region = re.sub(re.escape(name), " ", text, count=1, flags=re.I)
        # Poista tuotekoodit ja varastomäärärivit hinta-alueelta, etteivät kpl-saldot sotke paljoushintoja
        price_region = re.sub(r"tuotekoodi\s*:?\s*\S+", " ", price_region, flags=re.I)
        price_region = re.sub(
            r"(?:heti\s+netistä|myymälästä|varastossa|hyllyssä)[^\n]*",
            " ",
            price_region,
            flags=re.I,
        )

        sale, reg, disc = 0.0, 0.0, 0
        display_name = name

        if shop_name == "Power":
            # 1. Alennusprosentti ("SÄÄSTÄ 54 %" tai "-54 %")
            m_disc = re.search(
                r"(?:säästä|ale)\s*(\d{1,2})\s*%|-\s*(\d{1,2})\s*%",
                price_region,
                re.I,
            )
            if m_disc:
                disc = int(m_disc.group(1) or m_disc.group(2))

            # 2. Euromääräinen säästö ("Säästä 460 €" / "Säästä 49,10 €", ei "%")
            m_save = re.search(
                r"säästä\s*(\d[\d\s]*(?:[.,]\d{2})?)\s*(?:€|eur|,-)(?!\s*%)",
                price_region,
                re.I,
            )
            saved_eur = parse_price(m_save.group(1)) if m_save else 0.0

            # 3. Normaalihinta / 30 pv alin hinta
            reg_matches = re.findall(
                r"(?:aiempi\s+hinta|alin\s+hinta[^:\n]*|norm\.?\s*hinta|norm\.)\s*:?\s*(\d[\d\s]*(?:[.,]\d{2})?)\s*€",
                price_region,
                flags=re.I,
            )
            reg_vals = [parse_price(x) for x in reg_matches if parse_price(x) > 0]
            if reg_vals:
                reg = max(reg_vals)

            # 4. Alehinta pwr-price-elementistä tai suoraan Säästä-tekstin perästä
            dom_sale = parse_power_price(raw.get("domPrice") or "")
            if dom_sale > 0:
                sale = dom_sale
            else:
                m_after = re.search(
                    r"säästä\s+\d[\d\s.,]*\s*(?:%|€|eur)\s+(\d+(?:\s+\d{3})*(?:(?:\s*,\s*|\s+|\.)\d{2})?)",
                    price_region,
                    flags=re.I,
                )
                if m_after:
                    sale = parse_power_price(m_after.group(1))

            # 5. Täydennä puuttuva ale- tai normaalihinta
            if sale <= 0 and reg > 0:
                if saved_eur > 0 and reg > saved_eur:
                    sale = round(reg - saved_eur, 2)
                elif disc > 0:
                    sale = round(reg * (1 - disc / 100), 2)

            if reg <= 0 and sale > 0:
                if saved_eur > 0:
                    reg = round(sale + saved_eur, 2)
                elif disc > 0:
                    reg = round(sale / (1 - disc / 100), 2)

            # Myymälä-outletin varapolku, jos kortissa on kaksi tavallista €-hintaa ilman Säästä-lappua
            if sale <= 0 and reg <= 0:
                clean_p = re.sub(
                    r"säästä\s*\d[\d\s]*(?:[.,]\d{2})?\s*(?:€|eur|,-|%)",
                    " ",
                    price_region,
                    flags=re.I,
                )
                prices = extract_prices_from_text(clean_p)
                if len(prices) >= 2:
                    sale = prices[0]
                    reg = prices[-1]

            if reg > sale > 0:
                if disc == 0:
                    disc = round((1 - sale / reg) * 100)
            elif reg > 0 and sale >= reg:
                disc = 0
        else:
            disc_match = re.search(
                r"(?:säästä|ale)\s*-?\s*(\d{1,2})\s*%|-\s*(\d{1,2})\s*%",
                price_region,
                re.I,
            )
            if disc_match:
                disc = int(disc_match.group(1) or disc_match.group(2))

            save_match = re.search(
                r"säästä\s*(\d[\d\s]*(?:[.,]\d{2})?)\s*(?:€|eur|,-)(?!\s*%)",
                price_region,
                re.I,
            )
            saved_eur = parse_price(save_match.group(1)) if save_match else 0.0

            # Tunnista paljousalennukset (esim. "7,99 € / 3 kpl" tai "3 kpl 7,99 €")
            bulk_price, bulk_qty, bulk_span = 0.0, 0, None
            m_bulk = re.search(
                rf"(?:(\d[\d\s]*(?:[.,]\d{{2}})?)\s*(?:€|eur|,-)|(\d[\d\s]*,\d{{2}}))\s*/\s*(\d+)\s*{unit_words}\b",
                price_region,
                flags=re.I,
            )
            if m_bulk:
                qty_cand = int(m_bulk.group(3))
                if 2 <= qty_cand <= 24:
                    bulk_price = parse_price(m_bulk.group(1) or m_bulk.group(2))
                    bulk_qty = qty_cand
                    bulk_span = m_bulk.span()
            else:
                m_bulk = re.search(
                    rf"\b(\d+)\s*{unit_words}\s*(?:/|yht\.?|yhteensä|vain|nyt)?\s*(?:(\d[\d\s]*(?:[.,]\d{{2}})?)\s*(?:€|eur|,-)|(\d[\d\s]*,\d{{2}}))",
                    price_region,
                    flags=re.I,
                )
                if m_bulk:
                    qty_cand = int(m_bulk.group(1))
                    if 2 <= qty_cand <= 12:
                        bulk_price = parse_price(m_bulk.group(2) or m_bulk.group(3))
                        bulk_qty = qty_cand
                        bulk_span = m_bulk.span()

            price_text = price_region
            if bulk_span:
                price_text = price_text[:bulk_span[0]] + " " + price_text[bulk_span[1]:]

            price_text = re.sub(
                r"\(\s*\d[\d\s]*(?:[.,]\d{2})?\s*(?:€|eur)\s*/\s*[^)]+\)",
                " ",
                price_text,
                flags=re.I,
            )
            price_text = re.sub(
                r"\d[\d\s]*(?:[.,]\d{2})?\s*(?:€|eur)\s*/\s*(?:kk|kg|l|litra|m2?)\b",
                " ",
                price_text,
                flags=re.I,
            )
            price_text = re.sub(
                r"säästä\s*\d[\d\s]*(?:[.,]\d{2})?\s*(?:€|eur|,-|%)",
                " ",
                price_text,
                flags=re.I,
            )

            if bulk_qty >= 2 and bulk_price > 0:
                other_prices = extract_prices_from_text(price_text)
                unit_sale = bulk_price / bulk_qty
                unit_candidates = [
                    p for p in other_prices
                    if (unit_sale + 0.02) < p <= (bulk_price + 0.02)
                ]
                bundle_candidates = [p for p in other_prices if p > bulk_price + 0.02]

                bundle_reg = 0.0
                if unit_candidates:
                    bundle_reg = round(min(unit_candidates) * bulk_qty, 2)
                elif bundle_candidates:
                    bundle_reg = max(bundle_candidates)

                if bundle_reg > bulk_price:
                    sale = bulk_price
                    reg = bundle_reg
                    disc = round((1 - sale / reg) * 100)
                    display_name = f"{name} ({bulk_qty} kpl)"[:140]
                else:
                    disc = 0
            else:
                price_text = re.sub(
                    r"\d[\d\s]*(?:[.,]\d{2})?\s*(?:€|eur)\s*/\s*(?:kpl|pkt)\b",
                    " ",
                    price_text,
                    flags=re.I,
                )
                prices = extract_prices_from_text(price_text)
                if len(prices) >= 2:
                    sale = prices[0]
                    reg = prices[-1]
                    if disc == 0 and reg > sale:
                        disc = round((1 - sale / reg) * 100)
                elif len(prices) == 1:
                    sale = prices[0]
                    if disc > 0:
                        reg = round(sale / (1 - disc / 100), 2)
                    elif saved_eur > 0:
                        reg = round(sale + saved_eur, 2)
                        disc = round((saved_eur / reg) * 100)

        if disc >= MIN_DISCOUNT_SAVE and sale > 0:
            seen_links.add(link)
            seen_names.add(name_key)

            can_add = raw.get("canAddToCart")
            has_positive_stock = bool(re.search(
                r"verkkokaupassa|heti\s+netistä|toimitettavissa|toimitus\s+myymälöistä|toimitus\s+\d|click\s*&\s*collect\s+heti|heti\s+hyllyssä|heti\s+saatavilla|hyllyssä|(?<!ei\s)varastossa(?!\s*:?\s*0\b)",
                text,
                re.I,
            ))
            has_negative_stock = bool(re.search(
                r"ei\s+varastossa|loppuunmyyty|agotado|tilapäisesti\s+loppu|loppu\s+verkkokaupasta|verkkokaupasta\s+loppu|ei\s+saatavilla|sold\s+out|\bloppu\b",
                text,
                re.I,
            ))

            if has_negative_stock or can_add is False:
                in_stock = False
            elif assume_in_stock:
                in_stock = True
            elif can_add is True or has_positive_stock:
                in_stock = True
            else:
                in_stock = True

            category = (
                default_category
                if force_category
                else classify_category(name, default=default_category)
            )
            found.append({
                "shop": shop_name,
                "category": category,
                "name": display_name,
                "disc": disc,
                "sale": round(sale, 2),
                "reg": round(reg, 2),
                "inStock": in_stock,
                "link": link,
                "img": raw["img"],
            })
    return found


def scrape_playwright_shops() -> dict[str, list[dict]]:
    shop_configs = [
        {
            "name": "Kärkkäinen",
            "domain": "https://www.karkkainen.com",
            "selector": 'a[href*="/verkkokauppa/"]',
            "max_pages": MAX_PAGES_KARKKAINEN,
            "urls": [
                {"url": "https://www.karkkainen.com/verkkokauppa/outlet-tuotteet", "mode": "offset", "step": 48},
            ],
        },
        {
            "name": "Verkkokauppa.com",
            "domain": "https://www.verkkokauppa.com",
            "selector": 'a[href*="/fi/product/"], a[href*="/fi/outlet/yksittaiskappaleet/"]',
            "max_pages": 5,
            "urls": [
                {"url": "https://www.verkkokauppa.com/fi/outlet/", "mode": "page", "step": 1},
            ],
        },
        {
            "name": "Motonet",
            "domain": "https://www.motonet.fi",
            "selector": 'a[href*="/tuote/"]',
            "max_pages": 10,
            "max_empty": 4,
            "urls": [
                {"url": "https://www.motonet.fi/tarjoukset", "mode": "page", "extra_query": "pageSize=30"},
            ],
        },
        {
            "name": "Prisma",
            "domain": "https://www.prisma.fi",
            "selector": 'a[href*="/tuotteet/"]',
            "max_pages": MAX_PAGES_PRISMA,
            "max_empty": 5,
            "urls": [
                {"url": "https://www.prisma.fi/kampanjat/ale", "mode": "page"},
            ],
        },
        {
            "name": "Hintakaari",
            "domain": "https://www.hintakaari.fi",
            "selector": 'a[href*="/p/"], a[href*="/tuote/"]',
            "max_pages": MAX_PAGES_HINTAKAARI,
            "max_empty": 2,
            "urls": [
                {
                    "url": "https://www.hintakaari.fi/s/sale/",
                    "mode": "page",
                    "extra_query": "s%5BorderBy%5D=DISCOUNT&s%5Border%5D=DESC",
                    "include_page_one": True,
                },
            ],
        },
        {
            "name": "Power",
            "domain": "https://www.power.fi",
            "selector": 'a[href*="/o-"], a[href*="/p-"]',
            "max_scrolls": 20,
            "urls": [
                {
                    "url": "https://www.power.fi/outlet/?outlet=%5B4748%5D",
                    "mode": "scroll",
                    "default_category": "Elektroniikka",
                },
                {
                    "url": "https://www.power.fi/tarjoukset/varastontyhjennys/all/?stock=%5BWebStock%5D",
                    "mode": "scroll",
                    "default_category": "Elektroniikka",
                },
                {
                    "url": "https://www.power.fi/tarjoukset/varastontyhjennys/all/?cnc=%5B4748%5D",
                    "mode": "scroll",
                    "default_category": "Elektroniikka",
                },
            ],
        },
        {
            "name": "Outlet PC",
            "domain": "https://outlet-pc.com",
            "selector": 'a[href*="/products/"]',
            "max_scrolls": 15,
            "urls": [
                {
                    "url": "https://outlet-pc.com/FI/collections/panales-desechables",
                    "mode": "scroll",
                    "default_category": "Lapset & vauvat",
                    "force_category": True,
                },
                {
                    "url": "https://outlet-pc.com/FI/collections/supermercado",
                    "mode": "scroll",
                    "default_category": "Elintarvikkeet",
                },
                {
                    "url": "https://outlet-pc.com/FI/collections/bricolaje-y-jardin",
                    "mode": "scroll",
                    "default_category": "Työkalut & rakentaminen",
                },
            ],
        },
    ]

    results_by_shop = {cfg["name"]: [] for cfg in shop_configs}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            locale="fi-FI",
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        for cfg in shop_configs:
            shop = cfg["name"]
            seen_links = set()
            seen_names = set()
            max_pages = cfg.get("max_pages", 10)
            max_scrolls = cfg.get("max_scrolls", 12)
            max_empty = cfg.get("max_empty", 2)

            for entry in cfg["urls"]:
                base_url = entry["url"]
                mode = entry.get("mode", "page")
                step = entry.get("step", 1)
                extra_query = entry.get("extra_query", "")
                include_page_one = bool(entry.get("include_page_one", False))
                default_cat = entry.get("default_category", "Muut")
                force_cat = bool(entry.get("force_category", False))

                if mode == "scroll":
                    print(f"[{shop}] Haetaan (scroll): {base_url}")
                    try:
                        page.goto(base_url, wait_until="domcontentloaded", timeout=35000)
                        page.wait_for_timeout(3500)
                        dismiss_cookies(page)

                        filter_active = False
                        if shop == "Outlet PC":
                            filter_active = enable_outletpc_in_stock_filter(page)

                        prev_count = 0
                        stagnant = 0
                        for s_idx in range(max_scrolls):
                            cur_count = page.locator(cfg["selector"]).count()
                            if cur_count <= prev_count and s_idx > 0:
                                stagnant += 1
                                if stagnant >= 2:
                                    break
                            else:
                                stagnant = 0
                                prev_count = cur_count

                            page.evaluate(
                                """(sel) => {
                                    const els = document.querySelectorAll(sel);
                                    if (els.length > 0) {
                                        els[els.length - 1].scrollIntoView({ behavior: 'instant', block: 'end' });
                                    }
                                    window.scrollBy(0, 600);
                                }""",
                                cfg["selector"],
                            )
                            page.wait_for_timeout(600)

                            for more_sel in (
                                'button:has-text("Näytä lisää")',
                                'button:has-text("Lataa lisää")',
                                'a:has-text("Näytä lisää")',
                            ):
                                try:
                                    btn = page.locator(more_sel).first
                                    if btn.is_visible(timeout=300):
                                        btn.scroll_into_view_if_needed(timeout=1000)
                                        btn.click(timeout=1500)
                                        break
                                except Exception:
                                    continue

                            page.wait_for_timeout(1800)

                        extracted = extract_cards_from_page(page, cfg["selector"])
                        if not extracted:
                            print(f"[{shop} DEBUG] Title: {page.title()!r} | URL: {page.url}")
                            continue

                        if shop == "Power":
                            sample = extracted[0]["text"].replace("\n", " | ")[:220]
                            print(f"[Power SAMPLE] domPrice={extracted[0].get('domPrice')!r} | {sample}")
                        elif shop == "Outlet PC":
                            sample = extracted[0]["text"].replace("\n", " | ")[:220]
                            print(
                                f"[Outlet PC SAMPLE] filter={filter_active} "
                                f"canAdd={extracted[0].get('canAddToCart')} "
                                f"btns={extracted[0].get('btnTexts')} | {sample}"
                            )

                        new_items = parse_extracted_items(
                            extracted,
                            shop,
                            cfg["domain"],
                            seen_links,
                            seen_names,
                            default_category=default_cat,
                            force_category=force_cat,
                            assume_in_stock=filter_active,
                        )
                        results_by_shop[shop].extend(new_items)
                        print(
                            f"[{shop}] Kortteja: {len(extracted)}, uusia ≥{MIN_DISCOUNT_SAVE}%: "
                            f"{len(new_items)} (yht. {len(results_by_shop[shop])})"
                        )
                        if len(new_items) == 0 and shop not in ("Power", "Outlet PC"):
                            sample = extracted[0]["text"].replace("\n", " | ")[:160]
                            print(f"[{shop} SAMPLE] {sample}")
                    except Exception as e:
                        print(f"[{shop}] Virhe sivulla {base_url}: {e}")
                    continue

                empty_streak = 0
                for idx in range(max_pages):
                    if idx == 0 and not include_page_one:
                        url = f"{base_url}?{extra_query}" if extra_query else base_url
                    elif mode == "offset":
                        url = f"{base_url}?offset={idx * step}"
                    else:
                        sep = "&" if "?" in base_url else "?"
                        suffix = f"&{extra_query}" if extra_query else ""
                        url = f"{base_url}{sep}{mode}={idx + 1}{suffix}"

                    print(f"[{shop}] Haetaan: {url}")
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=35000)
                        page.wait_for_timeout(2800)
                        if idx == 0:
                            dismiss_cookies(page)
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
                        page.wait_for_timeout(800)

                        extracted = extract_cards_from_page(page, cfg["selector"])
                        if not extracted:
                            if idx == 0:
                                print(f"[{shop} DEBUG] Title: {page.title()!r} | URL: {page.url}")
                            break

                        if idx == 0 and shop in ("Motonet", "Prisma", "Hintakaari"):
                            sample = extracted[0]["text"].replace("\n", " | ")[:200]
                            print(
                                f"[{shop} SAMPLE] name={extracted[0].get('name')!r} "
                                f"canAdd={extracted[0].get('canAddToCart')} | {sample}"
                            )

                        new_items = parse_extracted_items(
                            extracted,
                            shop,
                            cfg["domain"],
                            seen_links,
                            seen_names,
                            default_category=default_cat,
                            force_category=force_cat,
                        )
                        results_by_shop[shop].extend(new_items)
                        print(
                            f"[{shop}] Kortteja: {len(extracted)}, uusia ≥{MIN_DISCOUNT_SAVE}%: "
                            f"{len(new_items)} (yht. {len(results_by_shop[shop])})"
                        )

                        if idx == 0 and extracted and len(new_items) == 0 and shop not in ("Motonet", "Prisma", "Hintakaari"):
                            sample = extracted[0]["text"].replace("\n", " | ")[:160]
                            print(f"[{shop} SAMPLE] {sample}")

                        if len(new_items) == 0:
                            empty_streak += 1
                            if empty_streak >= max_empty:
                                print(f"[{shop}] {max_empty} tyhjää sivua peräkkäin, lopetetaan osio.")
                                break
                        else:
                            empty_streak = 0
                    except Exception as e:
                        print(f"[{shop}] Virhe sivulla {url}: {e}")
                        break

        browser.close()

    return results_by_shop


def send_ntfy(title: str, lines: list[str], click_url: str):
    if not NTFY_TOPIC:
        return
    body = "\n".join(lines)
    safe_title = title.encode("ascii", "ignore").decode("ascii").strip() or "Ale-tutka"
    try:
        r = requests.post(
            f"https://ntfy.sh/{NTFY_TOPIC}",
            data=body.encode("utf-8"),
            headers={
                "Title": safe_title,
                "Priority": "default",
                "Click": click_url,
            },
            timeout=15,
        )
        print(f"[ntfy] Lähetetty (HTTP {r.status_code})")
    except Exception as e:
        print(f"[ntfy] Virhe: {e}")


def send_discord(header_text: str, deals: list[dict]):
    if not DISCORD_WEBHOOK_URL:
        return
    shown = deals[:20]
    for i in range(0, len(shown), 10):
        chunk = shown[i:i + 10]
        embeds = []
        for item in chunk:
            embed = {
                "title": f"-{item['disc']}% | {item['name'][:200]}",
                "url": item["link"],
                "description": (
                    f"**{item['sale']:.2f} €** ~~{item['reg']:.2f} €~~ • **{item['shop']}** ({item.get('category', 'Muut')})"
                ),
                "color": 0xEF4444,
            }
            if item.get("img"):
                embed["thumbnail"] = {"url": item["img"]}
            embeds.append(embed)

        payload = {"embeds": embeds}
        if i == 0:
            extra = f" (näytetään 20 kovinta, loput: {PAGES_URL})" if len(deals) > 20 else ""
            payload["content"] = f"{header_text}{extra}"

        try:
            r = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=15)
            print(f"[Discord] Erä {i // 10 + 1} lähetetty (HTTP {r.status_code})")
            time.sleep(1.0)
        except Exception as e:
            print(f"[Discord] Virhe: {e}")


def handle_alerts(all_items: list[dict]):
    qualifying = [
        item for item in all_items
        if item["disc"] >= ALERT_MIN_DISCOUNT and item["inStock"]
    ]

    if os.path.exists(NOTIFIED_FILE):
        try:
            with open(NOTIFIED_FILE, "r", encoding="utf-8") as f:
                notified_links = set(json.load(f))
        except Exception:
            notified_links = set()
    else:
        notified_links = set()

    has_channel = bool(NTFY_TOPIC or DISCORD_WEBHOOK_URL)

    if not has_channel:
        if not os.path.exists(NOTIFIED_FILE):
            with open(NOTIFIED_FILE, "w", encoding="utf-8") as f:
                json.dump([], f)
        print(f"[Hälytykset] Kanavaa ei asetettu (≥{ALERT_MIN_DISCOUNT}% varastossa: {len(qualifying)} kpl).")
        return

    if not notified_links:
        notified_links = {item["link"] for item in qualifying}
        with open(NOTIFIED_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(notified_links), f, ensure_ascii=False, indent=2)

        top5 = qualifying[:5]
        lines = [
            f"Seuranta aktivoitu! Nyt varastossa {len(qualifying)} kpl >={ALERT_MIN_DISCOUNT}% tuotteita. Top 5:"
        ]
        for it in top5:
            lines.append(f"-{it['disc']}% | {it['sale']:.2f} € ({it['shop']}): {it['name']}")
        send_ntfy(f"Ale-tutka aktivoitu ({len(qualifying)} kpl)", lines, PAGES_URL)
        send_discord(
            f"**Ale-tutka aktivoitu!** Seurannassa nyt {len(qualifying)} kpl ≥{ALERT_MIN_DISCOUNT}% tarjousta. Tässä 5 kovinta:",
            top5,
        )
        print(f"[Hälytykset] Ensiajo alustettu ({len(notified_links)} tuotetta).")
        return

    new_deals = [item for item in qualifying if item["link"] not in notified_links]
    print(f"[Hälytykset] Uusia ≥{ALERT_MIN_DISCOUNT}% tarjouksia: {len(new_deals)} kpl")

    if not new_deals:
        return

    ntfy_lines = [
        f"-{it['disc']}% | {it['sale']:.2f} € (norm. {it['reg']:.2f} €) | {it['shop']}: {it['name']}"
        for it in new_deals[:15]
    ]
    if len(new_deals) > 15:
        ntfy_lines.append(f"...ja {len(new_deals) - 15} muuta sivulla!")

    click_target = new_deals[0]["link"] if len(new_deals) == 1 else PAGES_URL
    send_ntfy(f"Uusia >={ALERT_MIN_DISCOUNT}% aleja ({len(new_deals)} kpl)", ntfy_lines, click_target)
    send_discord(f"**{len(new_deals)} uutta ≥{ALERT_MIN_DISCOUNT}% tarjousta löytyi!**", new_deals)

    notified_links.update(item["link"] for item in new_deals)
    with open(NOTIFIED_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(notified_links), f, ensure_ascii=False, indent=2)


def main():
    now_iso = datetime.now(timezone.utc).isoformat()
    prev_first_seen = load_previous_first_seen()

    all_items = []
    counts = {}

    sk_items = scrape_saastokuoppa()
    all_items.extend(sk_items)
    counts["Säästökuoppa"] = len(sk_items)

    for wc_cfg in WOOCOMMERCE_SHOPS:
        wc_items = scrape_woocommerce_shop(wc_cfg)
        all_items.extend(wc_items)
        counts[wc_cfg["name"]] = len(wc_items)

    pw_results = scrape_playwright_shops()
    for shop_name, items in pw_results.items():
        all_items.extend(items)
        counts[shop_name] = len(items)

    for item in all_items:
        item["first_seen"] = prev_first_seen.get(item["link"]) or now_iso

    all_items.sort(key=lambda x: (-x["disc"], x["sale"]))
    counts["total"] = len(all_items)

    payload = {
        "updated_at": now_iso,
        "counts": counts,
        "items": all_items,
    }

    with open(DEALS_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"Tallennettu {DEALS_FILE}: {counts}")
    handle_alerts(all_items)


if __name__ == "__main__":
    main()
