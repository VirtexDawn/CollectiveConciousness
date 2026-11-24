import copy
import json
from datetime import datetime
from typing import Optional, Dict, Any, List, Callable
from .Config import SAVE_TEMPLATE_PATH, MAX_SAVE_SLOTS
from .Models import Player, Settings
from .JSONManager import get_json_manager
from . import CacheEngine

_DEFAULT_SAVE_TEMPLATE_FALLBACK: Dict[str, Any] = {
    "Name": "Save Slot [X]",
    "DateOfCreation": "00/00/0000",
    "Progression": {
        "Weapons": {
            "Warlord": [],
            "Chargeback": [],
            "Sparrow": [],
            "BattleAngel": [],
        },
        "Armor": [],
        "Almanac": [1000, 1001, 1002, 1003],
        "Campaign": [0],
    },
    "Currencies": {
        "Cash": 0,
        "Diamond": 0,
        "Blueprint": 0,
    },
    "Statistics": {
        "TotalKill": 0,
        "TotalDeath": 0,
        "TotalDefeat": 0,
        "TotalWin": 0,
    },
}


def _slot_key_from_index(slot_index: int) -> str:
    return f"SaveSlot_{slot_index}"


def _parse_slot_index(slot_name: str) -> Optional[int]:
    if isinstance(slot_name, str) and slot_name.startswith("SaveSlot_"):
        suffix = slot_name.split("_", 1)[1]
        if suffix.isdigit():
            idx = int(suffix)
            if 1 <= idx <= MAX_SAVE_SLOTS:
                return idx
    return None


def get_save_template() -> Dict[str, Any]:
    """Membaca blueprint SaveTemplate.json secara aman."""
    jm = get_json_manager()
    loaded = jm.load_config(
        SAVE_TEMPLATE_PATH,
        default=_DEFAULT_SAVE_TEMPLATE_FALLBACK,
        use_cache=True,
        copy_data=True,
    )
    if not isinstance(loaded, dict):
        return copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK)
    return loaded


def _build_new_slot_payload(slot_index: int, custom_name: Optional[str] = None) -> Dict[str, Any]:
    """Mengkloning SaveTemplate.json dan mengisi placeholder [X] serta DateOfCreation."""
    payload = get_save_template()
    raw_name = (custom_name or "").strip()
    if raw_name:
        payload["Name"] = raw_name
    else:
        tpl_name = str(payload.get("Name") or "Save Slot [X]")
        payload["Name"] = tpl_name.replace("[X]", str(slot_index))

    if not payload.get("DateOfCreation") or payload.get("DateOfCreation") == "00/00/0000":
        payload["DateOfCreation"] = datetime.now().strftime("%d/%m/%Y")

    payload.setdefault("Progression", copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK["Progression"]))
    payload.setdefault("Currencies", copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK["Currencies"]))
    payload.setdefault("Statistics", copy.deepcopy(_DEFAULT_SAVE_TEMPLATE_FALLBACK["Statistics"]))
    return payload


def _hydrate_save_slots_cache(force_db: bool = False) -> Dict[int, Dict[str, Any]]:
    """Memuat seluruh SaveSlot yang ada di SQLite ke _SAVE_SLOTS_CACHE."""
    if CacheEngine._SAVE_SLOTS_CACHE and not force_db:
        return CacheEngine._SAVE_SLOTS_CACHE

    CacheEngine._SAVE_SLOTS_CACHE.clear()
    rows = Player.select().where(Player.sub_domain == 'SaveSlot')
    for row in rows:
        idx = _parse_slot_index(row.name)
        if idx is None:
            continue
        try:
            data = json.loads(row.attributes) if row.attributes else {}
        except (json.JSONDecodeError, TypeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data["_slot_index"] = idx
        data["_slot_key"] = row.name
        CacheEngine._SAVE_SLOTS_CACHE[idx] = data

    return CacheEngine._SAVE_SLOTS_CACHE


def _ensure_default_save_slot():
    """Memastikan hanya Slot 1 default yang dibuat saat pertama kali database diinisialisasi."""
    try:
        existing = list(Player.select().where(Player.sub_domain == 'SaveSlot'))
        if not existing:
            slot1_data = _build_new_slot_payload(1)
            Player.create(
                sub_domain='SaveSlot',
                name=_slot_key_from_index(1),
                attributes=json.dumps(slot1_data),
            )
            slot1_data["_slot_index"] = 1
            slot1_data["_slot_key"] = _slot_key_from_index(1)
            CacheEngine._SAVE_SLOTS_CACHE[1] = slot1_data

        row = Settings.get_or_none((Settings.sub_domain == 'System') & (Settings.key == 'active_save_slot'))
        if row is None:
            Settings.create(sub_domain='System', key='active_save_slot', value=json.dumps(1))
    except Exception:
        pass


class RealtimeDataEditor:
    """
    Engine sinkronisasi data realtime:
    1. Menulis perubahan ke SQLite secara atomik.
    2. Menimpa (overwrite) cache RAM secara langsung tanpa stale read.
    3. Memancarkan notifikasi ke seluruh komponen UI yang terdaftar.
    """

    def __init__(self):
        self._observers: Dict[str, Callable[[Dict[str, Any]], None]] = {}
        self._auto_id_counter: int = 0

    def subscribe(
        self,
        callback: Callable[[Dict[str, Any]], None],
        observer_id: Optional[str] = None,
    ) -> str:
        """
        Mendaftarkan listener perubahan data.
        Gunakan `observer_id` tetap (misal 'main_menu_top_bar') agar re-init widget
        otomatis menimpa listener lama tanpa duplikasi.
        """
        if not observer_id:
            self._auto_id_counter += 1
            observer_id = f"obs_{self._auto_id_counter}"
        self._observers[observer_id] = callback
        return observer_id

    def unsubscribe(self, observer_id: str):
        self._observers.pop(observer_id, None)

    def notify(self, payload: Dict[str, Any]):
        for obs_id, cb in list(self._observers.items()):
            try:
                cb(payload)
            except Exception as exc:
                print(f"[RealtimeDataEditor] Observer '{obs_id}' error: {exc}")

    def overwrite_slot_cache(self, slot_index: int, slot_data: Dict[str, Any]):
        """Menimpa langsung cache RAM untuk slot tertentu dan menyegarkan _DB_CACHE."""
        cached_copy = copy.deepcopy(slot_data)
        cached_copy["_slot_index"] = slot_index
        cached_copy["_slot_key"] = _slot_key_from_index(slot_index)
        CacheEngine._SAVE_SLOTS_CACHE[slot_index] = cached_copy

        for key in list(CacheEngine._DB_CACHE.keys()):
            if key.startswith("player:"):
                del CacheEngine._DB_CACHE[key]

    def remove_slot_from_cache(self, slot_index: int):
        CacheEngine._SAVE_SLOTS_CACHE.pop(slot_index, None)
        for key in list(CacheEngine._DB_CACHE.keys()):
            if key.startswith("player:"):
                del CacheEngine._DB_CACHE[key]

    def edit_data(
        self,
        path: str,
        value: Any,
        slot_index: Optional[int] = None,
        mode: str = "set",
    ) -> bool:
        """
        Mengedit nilai pada Save Slot secara realtime via dot-path.
        Contoh:
            edit_data("Currencies.Cash", 2500)
            edit_data("Currencies.Diamond", 50, mode="add")
            edit_data("Name", "Commander Zero", slot_index=2)
            edit_data("Progression.Almanac", 1004, mode="append")
        """
        CacheEngine.ensure_db_ready()

        target_idx = slot_index if slot_index is not None else get_active_slot_index()
        slots = _hydrate_save_slots_cache()
        if target_idx not in slots:
            return False

        updated = copy.deepcopy(slots[target_idx])
        parts = [p for p in path.split(".") if p]
        if not parts:
            return False

        curr: Any = updated
        for part in parts[:-1]:
            if not isinstance(curr.get(part), dict):
                curr[part] = {}
            curr = curr[part]

        leaf = parts[-1]
        old_val = copy.deepcopy(curr.get(leaf))

        if mode == "add":
            base_num = old_val if isinstance(old_val, (int, float)) else 0
            new_val = base_num + value
            if isinstance(new_val, (int, float)) and parts[0] == "Currencies":
                new_val = max(0, int(new_val))
        elif mode == "append":
            target_list = list(old_val) if isinstance(old_val, list) else []
            if value not in target_list:
                target_list.append(value)
            new_val = target_list
        elif mode == "remove":
            target_list = list(old_val) if isinstance(old_val, list) else []
            if value in target_list:
                target_list.remove(value)
            new_val = target_list
        else:
            new_val = value
            if isinstance(new_val, (int, float)) and parts[0] == "Currencies":
                new_val = max(0, int(new_val))

        curr[leaf] = new_val

        # 1. Simpan ke SQLite
        db_payload = {k: v for k, v in updated.items() if not k.startswith("_")}
        slot_key = _slot_key_from_index(target_idx)
        row = Player.get_or_none((Player.sub_domain == 'SaveSlot') & (Player.name == slot_key))
        if row is None:
            return False
        row.attributes = json.dumps(db_payload)
        row.save()

        # 2. Overwrite cache RAM secara langsung
        self.overwrite_slot_cache(target_idx, db_payload)

        # 3. Pancarkan perubahan ke seluruh UI yang sedang aktif
        active_idx = get_active_slot_index()
        self.notify({
            "event": "save_data_updated",
            "slot_index": target_idx,
            "is_active_slot": (target_idx == active_idx),
            "path": path,
            "top_key": parts[0],
            "old_value": old_val,
            "new_value": new_val,
            "slot_data": copy.deepcopy(CacheEngine._SAVE_SLOTS_CACHE[target_idx]),
        })
        return True


_REALTIME_DATA_EDITOR: Optional[RealtimeDataEditor] = None


def get_data_editor() -> RealtimeDataEditor:
    global _REALTIME_DATA_EDITOR
    if _REALTIME_DATA_EDITOR is None:
        _REALTIME_DATA_EDITOR = RealtimeDataEditor()
    return _REALTIME_DATA_EDITOR


def subscribe_data_change(
    callback: Callable[[Dict[str, Any]], None],
    observer_id: Optional[str] = None,
) -> str:
    return get_data_editor().subscribe(callback, observer_id=observer_id)


def unsubscribe_data_change(observer_id: str):
    get_data_editor().unsubscribe(observer_id)


def get_active_slot_index() -> int:
    """Mengembalikan indeks slot aktif (1..10)."""
    CacheEngine.ensure_db_ready()
    slots = _hydrate_save_slots_cache()

    if CacheEngine._ACTIVE_SAVE_SLOT_INDEX is not None and CacheEngine._ACTIVE_SAVE_SLOT_INDEX in slots:
        return CacheEngine._ACTIVE_SAVE_SLOT_INDEX

    row = Settings.get_or_none((Settings.sub_domain == 'System') & (Settings.key == 'active_save_slot'))
    saved_idx: Optional[int] = None
    if row and row.value is not None:
        try:
            parsed = json.loads(row.value)
            if isinstance(parsed, int):
                saved_idx = parsed
        except (json.JSONDecodeError, TypeError):
            pass

    if saved_idx in slots:
        CacheEngine._ACTIVE_SAVE_SLOT_INDEX = saved_idx
        return saved_idx

    fallback_idx = min(slots.keys()) if slots else 1
    CacheEngine._ACTIVE_SAVE_SLOT_INDEX = fallback_idx
    return fallback_idx


def list_save_slots() -> List[Dict[str, Any]]:
    """Mengembalikan seluruh save slot yang sudah dibuat (terurut 1..10)."""
    CacheEngine.ensure_db_ready()
    slots = _hydrate_save_slots_cache()
    active_idx = get_active_slot_index()

    result: List[Dict[str, Any]] = []
    for idx in sorted(slots.keys()):
        item = copy.deepcopy(slots[idx])
        item["slot_index"] = idx
        item["slot_key"] = _slot_key_from_index(idx)
        item["is_active"] = (idx == active_idx)
        result.append(item)
    return result


def get_save_slot(slot_index: int) -> Optional[Dict[str, Any]]:
    CacheEngine.ensure_db_ready()
    slots = _hydrate_save_slots_cache()
    data = slots.get(slot_index)
    if data is None:
        return None
    res = copy.deepcopy(data)
    res["slot_index"] = slot_index
    res["slot_key"] = _slot_key_from_index(slot_index)
    res["is_active"] = (slot_index == get_active_slot_index())
    return res


def get_active_save_slot() -> Dict[str, Any]:
    """Mengembalikan data lengkap Save Slot yang sedang aktif."""
    active_idx = get_active_slot_index()
    slot = get_save_slot(active_idx)
    if slot is not None:
        return slot
    _ensure_default_save_slot()
    _hydrate_save_slots_cache(force_db=True)
    return get_save_slot(1) or _build_new_slot_payload(1)


def create_save_slot(
    custom_name: Optional[str] = None,
    auto_select: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    Membuat Save Slot baru saat tombol [+] ditekan di ProfileFactory.
    Mengalokasikan nomor slot kosong terkecil antara 1..10.
    Mengembalikan None jika sudah mencapai batas 10 slot.
    """
    CacheEngine.ensure_db_ready()
    slots = _hydrate_save_slots_cache()

    if len(slots) >= MAX_SAVE_SLOTS:
        return None

    next_idx = next((i for i in range(1, MAX_SAVE_SLOTS + 1) if i not in slots), None)
    if next_idx is None:
        return None

    new_data = _build_new_slot_payload(next_idx, custom_name=custom_name)
    slot_key = _slot_key_from_index(next_idx)

    Player.create(
        sub_domain='SaveSlot',
        name=slot_key,
        attributes=json.dumps(new_data),
    )

    editor = get_data_editor()
    editor.overwrite_slot_cache(next_idx, new_data)

    if auto_select:
        CacheEngine._ACTIVE_SAVE_SLOT_INDEX = next_idx
        row, _ = Settings.get_or_create(sub_domain='System', key='active_save_slot')
        row.value = json.dumps(next_idx)
        row.save()
        CacheEngine.clear_cache('settings')

    created_view = get_save_slot(next_idx)
    editor.notify({
        "event": "save_slot_created",
        "slot_index": next_idx,
        "is_active_slot": (next_idx == get_active_slot_index()),
        "path": "All",
        "top_key": "All",
        "slot_data": copy.deepcopy(created_view),
    })
    return created_view


def rename_save_slot(slot_index: int, new_name: str) -> bool:
    """Mengubah nama Save Slot dan langsung menyinkronkan DB, cache RAM, dan UI."""
    clean_name = (new_name or "").strip()
    if not clean_name:
        return False
    return get_data_editor().edit_data("Name", clean_name, slot_index=slot_index, mode="set")


def select_save_slot(slot_index: int) -> bool:
    """Mengganti Save Slot aktif dan langsung menyegarkan seluruh UI (termasuk Currency Main Menu)."""
    CacheEngine.ensure_db_ready()
    slots = _hydrate_save_slots_cache()
    if slot_index not in slots:
        return False

    CacheEngine._ACTIVE_SAVE_SLOT_INDEX = slot_index
    row, _ = Settings.get_or_create(sub_domain='System', key='active_save_slot')
    row.value = json.dumps(slot_index)
    row.save()
    CacheEngine.clear_cache('settings')

    selected_view = get_save_slot(slot_index)
    get_data_editor().notify({
        "event": "active_slot_changed",
        "slot_index": slot_index,
        "is_active_slot": True,
        "path": "All",
        "top_key": "All",
        "slot_data": copy.deepcopy(selected_view),
    })
    return True


def delete_save_slot(slot_index: int) -> bool:
    """Menghapus Save Slot (minimal menyisakan 1 slot aktif)."""
    CacheEngine.ensure_db_ready()
    slots = _hydrate_save_slots_cache()
    if slot_index not in slots or len(slots) <= 1:
        return False

    slot_key = _slot_key_from_index(slot_index)
    Player.delete().where((Player.sub_domain == 'SaveSlot') & (Player.name == slot_key)).execute()

    editor = get_data_editor()
    editor.remove_slot_from_cache(slot_index)

    if get_active_slot_index() == slot_index:
        remaining_idx = min(CacheEngine._SAVE_SLOTS_CACHE.keys())
        select_save_slot(remaining_idx)
    else:
        editor.notify({
            "event": "save_slot_deleted",
            "slot_index": slot_index,
            "is_active_slot": False,
            "path": "All",
            "top_key": "All",
            "slot_data": copy.deepcopy(get_active_save_slot()),
        })
    return True


def edit_save_data(
    path: str,
    value: Any,
    slot_index: Optional[int] = None,
    mode: str = "set",
) -> bool:
    """Shortcut publik RealtimeDataEditor.edit_data()."""
    return get_data_editor().edit_data(path=path, value=value, slot_index=slot_index, mode=mode)


def set_currency(currency_type: str, amount: int, slot_index: Optional[int] = None) -> bool:
    """Menimpa nilai Cash / Diamond / Blueprint secara realtime dan meng-update UI Main Menu."""
    canon = currency_type.strip().capitalize()
    if canon not in ("Cash", "Diamond", "Blueprint"):
        return False
    return edit_save_data(f"Currencies.{canon}", int(amount), slot_index=slot_index, mode="set")


def add_currency(currency_type: str, delta: int, slot_index: Optional[int] = None) -> bool:
    """Menambah/mengurangi Cash / Diamond / Blueprint secara realtime dan meng-update UI Main Menu."""
    canon = currency_type.strip().capitalize()
    if canon not in ("Cash", "Diamond", "Blueprint"):
        return False
    return edit_save_data(f"Currencies.{canon}", int(delta), slot_index=slot_index, mode="add")


def get_currency(currency_type: str, slot_index: Optional[int] = None) -> int:
    """Membaca jumlah Cash / Diamond / Blueprint dari cache Save Slot secara O(1)."""
    canon = currency_type.strip().capitalize()
    slot = get_save_slot(slot_index) if slot_index is not None else get_active_save_slot()
    if not slot:
        return 0
    currencies = slot.get("Currencies") if isinstance(slot.get("Currencies"), dict) else {}
    return int(currencies.get(canon, 0))


def get_all_currencies(slot_index: Optional[int] = None) -> Dict[str, int]:
    """Mengembalikan dictionary {'Blueprint': int, 'Diamond': int, 'Cash': int} dari Save Slot."""
    slot = get_save_slot(slot_index) if slot_index is not None else get_active_save_slot()
    currencies = (slot.get("Currencies") if isinstance(slot, dict) and isinstance(slot.get("Currencies"), dict) else {})
    return {
        "Blueprint": int(currencies.get("Blueprint", 0)),
        "Diamond": int(currencies.get("Diamond", 0)),
        "Cash": int(currencies.get("Cash", 0)),
    }