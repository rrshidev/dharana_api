import os
import logging
import random
from datetime import date, datetime, timedelta
from typing import List, Optional, Dict

from app.config import settings
from app.data.asana_effects import ASANA_EFFECTS, ASANA_DIFFICULTY, ASANA_CONTRAINDICATIONS

logger = logging.getLogger(__name__)

CATEGORY_DESCRIPTIONS = {
    "sit_lie+": {"display_name": "Асаны сидя и лёжа", "description": "Список асан сидя и лёжа"},
    "stay+": {"display_name": "Асаны стоя", "description": "Список асан стоя"},
    "hand+": {"display_name": "Балансы на руках", "description": "Список балансов на руках"},
    "coup+": {"display_name": "Перевёрнутые асаны", "description": "Список перевернутых асан"},
    "sag+": {"display_name": "Прогибы", "description": "Список асан с прогибами"},
    "power+": {"display_name": "Силовые асаны", "description": "Список силовых асан"},
}

CATEGORY_DESCRIPTIONS_EN = {
    "sit_lie+": {"display_name": "Sitting & Lying Asanas", "description": "Sitting and lying asanas"},
    "stay+": {"display_name": "Standing Asanas", "description": "Standing asanas"},
    "hand+": {"display_name": "Arm Balances", "description": "Arm balance asanas"},
    "coup+": {"display_name": "Inverted Asanas", "description": "Inverted asanas"},
    "sag+": {"display_name": "Backbends", "description": "Backbending asanas"},
    "power+": {"display_name": "Strength Asanas", "description": "Strength asanas"},
}

SUPPORTED_LANGS = ("ru", "en")

# Corrected Russian display names for asanas whose filenames deviate from the
# proper spelling (typos, all-caps, missing spaces before parentheses).
NAME_RU_OVERRIDES = {
    "Маричасана 3": "Маричиасана 3",
    "Маричасана 4": "Маричиасана 4",
    "ВИРАБХАДРАСАНА 2": "Вирабхадрасана 2",
    "Уттхита Баддха Паршваконасанаv": "Уттхита Баддха Паршваконасана",
    "Васиштхасана(Вариация)": "Васиштхасана (вариация)",
    "Падангуштха Падма Утткатасана(Баланс)": "Падангуштха Падма Утткатасана (баланс)",
    "Уттхита Падангуштхасана(в наклоне)": "Уттхита Падангуштхасана (в наклоне)",
}


def normalize_lang(lang: Optional[str]) -> str:
    """Приводит значение к 'ru'|'en' (все не-'en' считаются 'ru')."""
    if lang and str(lang).lower().startswith('en'):
        return 'en'
    return 'ru'


def resolve_lang(lang: Optional[str], accept_language: Optional[str] = None) -> str:
    """Resolve the content language from an explicit ?lang= or the Accept-Language header."""
    if lang:
        lang = lang.strip().lower()
        if lang in SUPPORTED_LANGS:
            return lang
    if accept_language:
        for part in accept_language.split(","):
            code = part.split(";")[0].strip().lower()
            if code[:2] in SUPPORTED_LANGS:
                return code[:2]
    return "ru"


def parse_timezone_offset(timezone_str: Optional[str]) -> timedelta:
    """Парсит пояс вида 'UTC', 'UTC+3', 'UTC+3:30', 'UTC-5' → смещение от UTC.

    Тот же формат хранит и парсит Telegram-бот (daily_asana_handlers):
    приложение и веб сохраняют его без изменений.
    """
    if not timezone_str:
        return timedelta(0)
    tz_str = timezone_str.strip().upper()
    for prefix in ("UTC", "GMT"):
        if tz_str.startswith(prefix):
            tz_str = tz_str[len(prefix):].strip()
            break
    if not tz_str:
        return timedelta(0)

    sign = -1 if tz_str.startswith("-") else 1
    tz_str = tz_str.lstrip("+-")
    parts = tz_str.split(":")
    try:
        hours = int(parts[0])
        minutes = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return timedelta(0)
    return timedelta(hours=sign * hours, minutes=sign * minutes)


class AsanaService:
    def __init__(self):
        self.catalog_dir = os.path.join(settings.BOT_DATA_DIR, "catalog")
        self.basics_dir = os.path.join(settings.BOT_DATA_DIR, "basics")
        self.steps_dir = os.path.join(settings.BOT_DATA_DIR, "steps")
        self._categories_cache: Optional[Dict] = None
        self._en_names_cache: Optional[Dict] = None

    def _get_categories(self) -> Dict:
        if self._categories_cache is not None:
            return self._categories_cache

        categories = {}
        if not os.path.exists(self.catalog_dir):
            logger.error(f"Catalog directory not found: {self.catalog_dir}")
            return categories

        for entry in os.listdir(self.catalog_dir):
            entry_path = os.path.join(self.catalog_dir, entry)
            if os.path.isdir(entry_path) and entry in CATEGORY_DESCRIPTIONS:
                asana_files = set()
                for f in os.listdir(entry_path):
                    if f.endswith(".en.txt"):
                        continue
                    name = os.path.splitext(f)[0]
                    asana_files.add(name)
                categories[entry] = sorted(asana_files)

        self._categories_cache = categories
        return categories

    def get_all_categories(self, lang: Optional[str] = None) -> List[Dict]:
        categories = self._get_categories()
        descriptions = CATEGORY_DESCRIPTIONS_EN if lang == "en" else CATEGORY_DESCRIPTIONS
        result = []
        for cat_key, asana_names in categories.items():
            info = descriptions[cat_key]
            result.append({
                "id": cat_key,
                "display_name": info["display_name"],
                "description": info["description"],
                "asana_count": len(asana_names),
            })
        return result

    def get_category_asanas(self, category_id: str, lang: Optional[str] = None) -> List[Dict]:
        categories = self._get_categories()
        if category_id not in categories:
            return []
        asana_names = categories[category_id]
        return [self._build_asana_summary(name, category_id) for name in asana_names]

    def get_all_asanas(
        self,
        difficulty: Optional[int] = None,
        effect: Optional[str] = None,
        category: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict:
        categories = self._get_categories()
        all_asanas = []
        for cat_key, asana_names in categories.items():
            for name in asana_names:
                all_asanas.append((name, cat_key))

        filtered = []
        for name, cat_key in all_asanas:
            if category is not None:
                if cat_key != category:
                    continue
            if difficulty is not None:
                d = ASANA_DIFFICULTY.get(name)
                if d is None or d != difficulty:
                    continue
            if effect is not None:
                effects = ASANA_EFFECTS.get(name, [])
                if effect not in effects:
                    continue
            if search is not None:
                q = search.lower()
                en_names = self._load_en_names()
                if (
                    q not in name.lower()
                    and q not in (en_names.get(name) or "").lower()
                    and q not in NAME_RU_OVERRIDES.get(name, "").lower()
                ):
                    continue
            filtered.append((name, cat_key))

        total = len(filtered)
        page = filtered[offset : offset + limit]
        items = [self._build_asana_summary(name, cat_key) for name, cat_key in page]

        return {"total": total, "items": items, "limit": limit, "offset": offset}

    def resolve_asana_name(self, asana_name: str) -> Optional[tuple[str, str]]:
        """Находит (каноническое имя, категория) без учёта регистра/пробелов.

        Имена асан — это имена файлов каталога, поэтому URL вида
        ``/asana/СКРУТКА%20ЛЕЖА`` должен находить ``Скрутка лежа``. Возвращаем
        каноническое имя, чтобы страница могла сделать постоянный редирект.
        """
        target = (asana_name or "").strip()
        if not target:
            return None

        categories = self._get_categories()
        for cat_key, asana_names in categories.items():
            if target in asana_names:
                return target, cat_key

        folded = target.casefold()
        for cat_key, asana_names in categories.items():
            for name in asana_names:
                if name.casefold() == folded:
                    return name, cat_key
        return None

    def get_asana_detail(self, asana_name: str, lang: Optional[str] = None) -> Optional[Dict]:
        resolved = self.resolve_asana_name(asana_name)
        if resolved is None:
            return None
        asana_name, category_id = resolved

        description = self._read_description(category_id, asana_name, lang)

        image_filename = None
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            path = os.path.join(self.catalog_dir, category_id, f"{asana_name}{ext}")
            if os.path.exists(path):
                image_filename = f"{category_id}/{asana_name}{ext}"
                break

        descriptions = CATEGORY_DESCRIPTIONS_EN if lang == "en" else CATEGORY_DESCRIPTIONS
        return {
            "name": asana_name,
            "name_en": self._load_en_names().get(asana_name),
            "name_ru": NAME_RU_OVERRIDES.get(asana_name, asana_name),
            "category_id": category_id,
            "category_name": descriptions.get(category_id, {}).get(
                "display_name", category_id
            ),
            "description": description,
            "image_url": f"/api/v1/media/photos/{image_filename}" if image_filename else None,
            "difficulty": ASANA_DIFFICULTY.get(asana_name, 1),
            "effects": ASANA_EFFECTS.get(asana_name, []),
            "contraindications": ASANA_CONTRAINDICATIONS.get(asana_name, []),
        }

    def get_random_asana(self, lang: Optional[str] = None) -> Optional[Dict]:
        categories = self._get_categories()
        all_names = []
        for cat_key, asana_names in categories.items():
            for name in asana_names:
                all_names.append((name, cat_key))
        if not all_names:
            return None
        name, cat_key = random.choice(all_names)
        return self.get_asana_detail(name, lang)

    def get_daily_asana_name(self, day: Optional[date] = None) -> Optional[str]:
        """Детерминированная «Асана дня»: одна на календарные сутки для всех.

        Seed — только UTC-дата (без lang и прочего), список имён сортируется:
        порядок os.listdir нестабилен, без сортировки результат менялся бы
        между перезапусками/платформами.
        """
        categories = self._get_categories()
        all_names = sorted(
            {name for names in categories.values() for name in names}
        )
        if not all_names:
            return None
        if day is None:
            day = datetime.utcnow().date()
        rng = random.Random(day.isoformat())
        return rng.choice(all_names)

    def get_daily_asana(
        self, lang: Optional[str] = None, day: Optional[date] = None
    ) -> Optional[Dict]:
        name = self.get_daily_asana_name(day)
        if name is None:
            return None
        return self.get_asana_detail(name, lang)

    def get_basics(self, lang: Optional[str] = None) -> List[Dict]:
        return self._list_theory_items(self.basics_dir, "media/basics", lang)

    def get_steps(self, lang: Optional[str] = None) -> List[Dict]:
        return self._list_theory_items(self.steps_dir, None, lang)

    def _parse_theory_name(self, base_name: str) -> str:
        """Убирает ведущий числовой префикс ('9.ЧАКРЫ' -> 'ЧАКРЫ')."""
        name = base_name
        if name and name[0].isdigit():
            parts = name.split(".", 1)
            if len(parts) > 1:
                name = parts[1].strip()
        return name

    def _find_theory_file(self, directory: str, name: str, ext: str) -> Optional[str]:
        """Возвращает реальное имя файла в каталоге, чьё распарсенное имя == name."""
        if not os.path.exists(directory):
            return None
        if ext == ".txt":
            candidates = (name + ".txt",)
            # Файлы могут иметь числовой префикс: '9.ЧАКРЫ.txt'.
            for f in sorted(os.listdir(directory)):
                if f.endswith(".en.txt"):
                    continue
                if f.endswith(".txt") and self._parse_theory_name(f[:-4]) == name:
                    candidates = candidates + (f,)
        else:
            candidates = tuple()
            for f in sorted(os.listdir(directory)):
                if f.endswith(ext) and self._parse_theory_name(f[: -len(ext)]) == name:
                    candidates = candidates + (f,)
        for f in candidates:
            if os.path.exists(os.path.join(directory, f)):
                return f
        return None

    def _theory_en_title(self, directory: str, name: str) -> Optional[str]:
        """Первая строка <файл>.en.txt — локализованное название (для EN)."""
        for f in sorted(os.listdir(directory)):
            if f.endswith(".en.txt") and self._parse_theory_name(f[: -len(".en.txt")]) == name:
                try:
                    with open(os.path.join(directory, f), "r", encoding="utf-8") as fh:
                        title = fh.readline().strip()
                    note = title.find(" (")
                    if note != -1:
                        title = title[:note].strip()
                    return title or None
                except Exception as e:
                    logger.error(f"Error reading {os.path.join(directory, f)}: {e}")
                    return None
        return None

    def _read_theory_content(self, directory: str, name: str, lang: Optional[str]) -> str:
        """Читает контент раздела: для en — .en.txt (если есть), иначе ru."""
        if lang == "en":
            en_file = self._find_theory_file(directory, name, ".txt")
            if en_file:
                en_path = os.path.join(directory, en_file[:-4] + ".en.txt")
                if os.path.exists(en_path):
                    return self._read_file(en_path)
        ru_file = self._find_theory_file(directory, name, ".txt")
        if ru_file:
            return self._read_file(os.path.join(directory, ru_file))
        return ""

    def _theory_image_url(self, directory: str, name: str, media_prefix: Optional[str]) -> Optional[str]:
        """URL картинки раздела (PNG), если существует."""
        if not media_prefix:
            return None
        img_file = self._find_theory_file(directory, name, ".png")
        if not img_file:
            return None
        return f"/api/v1/{media_prefix}/{img_file}"

    def _list_theory_items(self, directory: str, media_prefix: Optional[str], lang: Optional[str]) -> List[Dict]:
        """Список теоретических разделов (basics/steps) с локализацией."""
        lang = normalize_lang(lang)
        if not os.path.exists(directory):
            return []
        seen = set()
        items = []
        for f in sorted(os.listdir(directory)):
            if not f.endswith(".txt") or f.endswith(".en.txt"):
                continue
            name = self._parse_theory_name(f[: -4])
            if not name or name in seen:
                continue
            seen.add(name)
            items.append({
                "name": name,
                "name_en": self._theory_en_title(directory, name),
                "content": self._read_theory_content(directory, name, lang),
                "image_url": self._theory_image_url(directory, name, media_prefix),
            })
        return items

    def _build_asana_summary(self, name: str, category_id: str) -> Dict:
        image_filename = None
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            path = os.path.join(self.catalog_dir, category_id, f"{name}{ext}")
            if os.path.exists(path):
                image_filename = f"{category_id}/{name}{ext}"
                break

        return {
            "name": name,
            "name_en": self._load_en_names().get(name),
            "name_ru": NAME_RU_OVERRIDES.get(name, name),
            "category_id": category_id,
            "image_url": f"/api/v1/media/photos/{image_filename}" if image_filename else None,
            "difficulty": ASANA_DIFFICULTY.get(name, 1),
            "effects": ASANA_EFFECTS.get(name, []),
            "description": self._read_description(category_id, name, None),
        }

    def _load_en_names(self) -> Dict:
        """Map asana name -> English display name (first line of {name}.en.txt)."""
        if self._en_names_cache is not None:
            return self._en_names_cache

        result = {}
        if not os.path.exists(self.catalog_dir):
            self._en_names_cache = result
            return result

        for entry in os.listdir(self.catalog_dir):
            entry_path = os.path.join(self.catalog_dir, entry)
            if not os.path.isdir(entry_path) or entry not in CATEGORY_DESCRIPTIONS:
                continue
            for f in os.listdir(entry_path):
                if not f.endswith(".en.txt"):
                    continue
                name = f[: -len(".en.txt")]
                path = os.path.join(entry_path, f)
                try:
                    with open(path, "r", encoding="utf-8") as fh:
                        title = fh.readline().strip()
                except Exception as e:
                    logger.error(f"Error reading {path}: {e}")
                    continue
                note = title.find(" (")
                if note != -1:
                    title = title[:note].strip()
                if title:
                    result[name] = title

        self._en_names_cache = result
        return result

    def _read_description(self, category_id: str, asana_name: str, lang: Optional[str]) -> str:
        """Read the asana description, preferring the localized .en.txt when requested."""
        if lang == "en":
            localized = os.path.join(self.catalog_dir, category_id, f"{asana_name}.en.txt")
            if os.path.exists(localized):
                return self._read_file(localized)
        return self._read_file(
            os.path.join(self.catalog_dir, category_id, f"{asana_name}.txt")
        )

    @staticmethod
    def _read_file(path: str) -> str:
        if not os.path.exists(path):
            return ""
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Error reading {path}: {e}")
            return ""

    def refresh_catalog_cache(self):
        """Invalidate cached category listing after filesystem changes."""
        self._categories_cache = None
        self._en_names_cache = None

    def _find_category(self, asana_name: str) -> Optional[str]:
        categories = self._get_categories()
        for cat_key, asana_names in categories.items():
            if asana_name in asana_names:
                return cat_key
        return None

    @staticmethod
    def validate_asana_name(name: str) -> str:
        clean = (name or "").strip()
        if not clean:
            raise ValueError("Название асаны обязательно")
        if any(ch in clean for ch in ('/', '\\', ':', '*', '?', '"', '<', '>', '|', '\0')):
            raise ValueError("Название содержит недопустимые символы")
        return clean

    def create_asana(self, *, name: str, category_id: str, description: str = "") -> str:
        """Create a new asana on disk (description .txt). Returns the asana name."""
        clean_name = self.validate_asana_name(name)
        if category_id not in CATEGORY_DESCRIPTIONS:
            raise ValueError(
                f"Неизвестная категория '{category_id}'. "
                f"Доступны: {', '.join(CATEGORY_DESCRIPTIONS)}"
            )
        cat_dir = os.path.join(self.catalog_dir, category_id)
        os.makedirs(cat_dir, exist_ok=True)
        txt_path = os.path.join(cat_dir, f"{clean_name}.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write((description or "").strip())
        self.refresh_catalog_cache()
        logger.info(f"Created asana '{clean_name}' in category '{category_id}'")
        return clean_name

    def update_asana_description(self, *, name: str, description: str) -> None:
        """Update (or create) the .txt description for an existing asana."""
        clean_name = self.validate_asana_name(name)
        category_id = self._find_category(clean_name)
        if category_id is None:
            raise ValueError(f"Асана '{clean_name}' не найдена")
        txt_path = os.path.join(self.catalog_dir, category_id, f"{clean_name}.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write((description or "").strip())
        self.refresh_catalog_cache()

    def upload_asana_photo(self, *, name: str, content: bytes, ext: str) -> str:
        """Save/replace an asana main photo; returns the media sub-path.

        Main photo formats: .jpg/.jpeg/.webp. The .png file is reserved for the
        Telegram-bot category thumbnail (upload_asana_thumbnail) and is preserved
        when replacing the main photo.
        """
        clean_name = self.validate_asana_name(name)
        category_id = self._find_category(clean_name)
        if category_id is None:
            raise ValueError(f"????? '{clean_name}' ?? ???????")
        ext = ext.lower()
        if ext not in (".jpg", ".jpeg", ".webp", ".png"):
            raise ValueError("?????? ???? ?????? ???? JPG, PNG ??? WebP")
        cat_dir = os.path.join(self.catalog_dir, category_id)
        # Replace other main-photo formats; preserve .png thumbnail unless the
        # uploaded file itself is .png.
        for old_ext in (".jpg", ".jpeg", ".webp", ".png"):
            old_path = os.path.join(cat_dir, f"{clean_name}{old_ext}")
            if old_ext == ext:
                continue
            if old_ext == ".png" and ext != ".png":
                continue
            if os.path.exists(old_path):
                os.remove(old_path)
        path = os.path.join(cat_dir, f"{clean_name}{ext}")
        with open(path, "wb") as f:
            f.write(content)
        self.refresh_catalog_cache()
        return f"{category_id}/{clean_name}{ext}"

    def upload_asana_thumbnail(self, *, name: str, content: bytes) -> str:
        """Save/replace an asana thumbnail (.png) for Telegram bot category lists."""
        clean_name = self.validate_asana_name(name)
        category_id = self._find_category(clean_name)
        if category_id is None:
            raise ValueError(f"Асана '{clean_name}' не найдена")
        cat_dir = os.path.join(self.catalog_dir, category_id)
        path = os.path.join(cat_dir, f"{clean_name}.png")
        with open(path, "wb") as f:
            f.write(content)
        self.refresh_catalog_cache()
        return f"{category_id}/{clean_name}.png"

    def delete_asana_files(self, *, name: str) -> Optional[str]:
        """Remove photo + description files (not the video). Returns category_id."""
        clean_name = self.validate_asana_name(name)
        category_id = self._find_category(clean_name)
        if category_id is None:
            return None
        cat_dir = os.path.join(self.catalog_dir, category_id)
        for ext in (".jpg", ".jpeg", ".png", ".webp", ".txt"):
            path = os.path.join(cat_dir, f"{clean_name}{ext}")
            if os.path.exists(path):
                os.remove(path)
        self.refresh_catalog_cache()
        logger.info(f"Deleted asana files for '{clean_name}'")
        return category_id


asana_service = AsanaService()
