"""
Gestionale Biciclette v1.0 - Applicazione Principale (Architettura moedena anno di porgettazione 2025)
Sistema di gestione completo per negozi di biciclette con architettura modulare ed modificabile.
Ogni funzionalità ha il suo database, controller e GUI specifici.

Autore: elios 1992
Versione: 1.1.0 final bro
Data inizio progetto: 2025 data fine progetto: da definire
"""
# type: ignore

import os
import sys
import time
import threading
import traceback
import zipfile
from tkinter import messagebox

import customtkinter as ctk  # type: ignore
from typing import Any, Optional, Dict, List, Tuple, Callable
try:
    from PIL import Image as PILImage
except Exception:
    PILImage = None  # type: ignore

# Aggiungi il percorso src al sys.path per importare i moduli locali
current_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.join(current_dir, "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

_crash_hooks_installed = False
_app_instance_active = False
_icon_text_patch_installed = False
_startup_trace_lock = threading.Lock()
_startup_trace_path = os.path.join(current_dir, "logs", "STARTUP_TRACE.txt")
_gui_errors_path = os.path.join(current_dir, "logs", "GUI_ERRORS.txt")


def log_step(msg: str) -> None:
    """Trace startup in logs/STARTUP_TRACE.txt (append)."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}\n"
    try:
        os.makedirs(os.path.join(current_dir, "logs"), exist_ok=True)
        with _startup_trace_lock:
            with open(_startup_trace_path, "a", encoding="utf-8") as trace_file:
                trace_file.write(line)
    except Exception:
        try:
            print(f"[STARTUP_TRACE] {line.strip()}", file=sys.stderr)
        except Exception:
            pass


def _append_gui_error(context: str, exc_type: Any, exc_value: Any, exc_traceback: Any) -> None:
    """Append GUI callback exceptions to logs/GUI_ERRORS.txt."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(os.path.join(current_dir, "logs"), exist_ok=True)
        with open(_gui_errors_path, "a", encoding="utf-8") as gui_log:
            gui_log.write(f"[{timestamp}] context={context}\n")
            traceback.print_exception(exc_type, exc_value, exc_traceback, file=gui_log)
            gui_log.write("-" * 80 + "\n")
    except Exception:
        try:
            print(f"[GUI_ERRORS] {timestamp} context={context} {exc_type}: {exc_value}", file=sys.stderr)
        except Exception:
            pass


def _append_icon_error(message: str, phase: str = "runtime", exc: BaseException | None = None) -> None:
    """Scrive errori sistema icone in logs/ICON_ERRORS.txt (append)."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    logs_dir = os.path.join(current_dir, "logs")
    try:
        os.makedirs(logs_dir, exist_ok=True)
        icon_log_path = os.path.join(logs_dir, "ICON_ERRORS.txt")
        with open(icon_log_path, "a", encoding="utf-8") as icon_file:
            icon_file.write(f"[{timestamp}] phase={phase} message={message}\n")
            if exc is not None:
                tb_text = "".join(traceback.format_exception(exc))
                icon_file.write(f"exception={type(exc).__name__}: {exc}\n")
                icon_file.write(tb_text)
                if not tb_text.endswith("\n"):
                    icon_file.write("\n")
    except Exception as log_error:
        print(f"[ICON_ERRORS] {timestamp} {phase}: {message} ({log_error})", file=sys.stderr)


_MOJIBAKE_MARKERS = (
    "\u00f0",
    "\u00c3",
    "\u00e2",
    "\u0440",
    "\u0432",
    "\u043f",
    "\u0451",
    "\u0401",
    "\u0402",
    "\u045f",
    "\u045c",
    "\u045e",
    "\u2122",
    "\u0178",
    "\u201c",
    "\u201d",
    "\u201e",
    "\u2122",
    "\u0161",
    "\x8f",
)


def _count_mojibake_markers(text: str) -> int:
    return sum(text.count(marker) for marker in _MOJIBAKE_MARKERS)


def _decode_mojibake_mixed_bytes(value: str) -> str | None:
    """Ricostruisce bytes da testo mojibake misto cp1252/cp1251 e tenta decode utf-8."""
    output = bytearray()
    for ch in value:
        code = ord(ch)
        if code <= 0xFF:
            output.append(code)
            continue
        encoded: bytes | None = None
        for encoding in ("cp1252", "cp1251", "latin-1"):
            try:
                candidate = ch.encode(encoding, errors="strict")
            except Exception:
                continue
            if len(candidate) == 1:
                encoded = candidate
                break
        if encoded is None:
            return None
        output.extend(encoded)
    try:
        return output.decode("utf-8", errors="strict")
    except Exception:
        return None


def _normalize_mojibake_text(value: str) -> str:
    """Normalizza testo mojibake UTF-8 mal decodificato (latin1/cp1252/cp1251)."""
    text = value
    if not any(marker in text for marker in _MOJIBAKE_MARKERS):
        return text

    for _ in range(2):
        best = text
        best_score = _count_mojibake_markers(text)
        candidates: list[str] = []

        for encoding in ("latin-1", "cp1252", "cp1251"):
            try:
                candidates.append(text.encode(encoding, errors="strict").decode("utf-8", errors="strict"))
            except Exception:
                pass

        mixed_candidate = _decode_mojibake_mixed_bytes(text)
        if mixed_candidate:
            candidates.append(mixed_candidate)

        for candidate in candidates:
            score = _count_mojibake_markers(candidate)
            if score < best_score:
                best = candidate
                best_score = score

        if best == text:
            break
        text = best
        if best_score == 0:
            break

    return text

def _install_icon_text_patch() -> None:
    """Patch CTk widget testuali per correggere automaticamente icone corrotte."""
    global _icon_text_patch_installed
    if _icon_text_patch_installed:
        return

    target_classes = ("CTkLabel", "CTkButton", "CTkCheckBox", "CTkRadioButton", "CTkSwitch")
    patched_any = False

    for class_name in target_classes:
        widget_cls = getattr(ctk, class_name, None)
        if widget_cls is None or getattr(widget_cls, "_text_mojibake_patch", False):
            continue
        try:
            original_init = widget_cls.__init__
            original_configure = getattr(widget_cls, "configure", None)

            def _patched_init(self: Any, *args: Any, __orig_init: Any = original_init, **kwargs: Any) -> Any:
                if "text" in kwargs:
                    raw_text = kwargs.get("text")
                    if isinstance(raw_text, str):
                        kwargs["text"] = _normalize_mojibake_text(raw_text)
                return __orig_init(self, *args, **kwargs)

            widget_cls.__init__ = _patched_init  # type: ignore[assignment]

            if callable(original_configure):
                def _patched_configure(self: Any, *args: Any, __orig_cfg: Any = original_configure, **kwargs: Any) -> Any:
                    if "text" in kwargs:
                        raw_text = kwargs.get("text")
                        if isinstance(raw_text, str):
                            kwargs["text"] = _normalize_mojibake_text(raw_text)
                    return __orig_cfg(self, *args, **kwargs)

                widget_cls.configure = _patched_configure  # type: ignore[assignment]
                if hasattr(widget_cls, "config"):
                    widget_cls.config = _patched_configure  # type: ignore[assignment]

            widget_cls._text_mojibake_patch = True  # type: ignore[attr-defined]
            patched_any = True
        except Exception as patch_error:
            _append_icon_error(f"Patch testo icone fallito su {class_name}", phase="icon_patch", exc=patch_error)

    if not patched_any:
        _append_icon_error("Nessun widget patchato per normalizzazione testo icone", phase="icon_patch")
    _icon_text_patch_installed = True


def _crash_diag(message: str) -> None:
    """Log minimale su stderr quando il logger applicativo non è disponibile."""
    try:
        print(f"[CRASH_HOOK] {message}", file=sys.stderr)
    except Exception:
        pass


def _write_crash_report(exc_type: Any, exc_value: Any, exc_traceback: Any, thread_name: str = "main") -> str:
    """Scrive un report crash completo in logs/CRASH_<timestamp>.txt."""
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    logs_dir = os.path.join(current_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    crash_path = os.path.join(logs_dir, f"CRASH_{timestamp}.txt")

    with open(crash_path, "w", encoding="utf-8") as crash_file:
        crash_file.write(f"timestamp={timestamp}\n")
        crash_file.write(f"thread={thread_name}\n")
        crash_file.write(f"python={sys.version}\n")
        crash_file.write(f"executable={sys.executable}\n")
        crash_file.write(f"cwd={os.getcwd()}\n")
        crash_file.write("=" * 80 + "\n")
        traceback.print_exception(exc_type, exc_value, exc_traceback, file=crash_file)

    return crash_path


def _install_global_crash_hooks() -> None:
    """Installa sys.excepthook e threading.excepthook con dump crash su file."""
    global _crash_hooks_installed
    if _crash_hooks_installed:
        return

    previous_sys_hook = sys.excepthook

    def _sys_hook(exc_type: Any, exc_value: Any, exc_traceback: Any) -> None:
        if exc_type is None:
            exc_type = RuntimeError
            if exc_value is None:
                exc_value = RuntimeError("Unhandled exception without exc_type")
            if exc_traceback is None:
                exc_traceback = getattr(exc_value, "__traceback__", None)

        # Interruzioni volontarie: non sono crash.
        try:
            if exc_type is not None and issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
                if callable(previous_sys_hook):
                    previous_sys_hook(exc_type, exc_value, exc_traceback)
                return
        except Exception as interrupt_hook_error:
            _crash_diag(f"Errore controllo KeyboardInterrupt/SystemExit: {interrupt_hook_error}")

        crash_path = ""
        try:
            crash_path = _write_crash_report(exc_type, exc_value, exc_traceback, thread_name="main")
            try:
                err_name = getattr(exc_type, "__name__", str(exc_type))
                logger.critical(
                    f"Crash non gestito. Dump: {crash_path}. {err_name}: {exc_value}",
                    "CRASH",
                )  # type: ignore[name-defined]
            except Exception as logger_crash_error:
                _crash_diag(f"Errore logger crash main: {logger_crash_error}")
        except Exception as crash_log_error:
            _crash_diag(f"Impossibile scrivere crash log main: {crash_log_error}")

        try:
            if callable(previous_sys_hook):
                previous_sys_hook(exc_type, exc_value, exc_traceback)
        except Exception as previous_hook_error:
            _crash_diag(f"Errore previous sys hook: {previous_hook_error}")
            traceback.print_exception(exc_type, exc_value, exc_traceback)

    sys.excepthook = _sys_hook

    if hasattr(threading, "excepthook"):
        previous_thread_hook = threading.excepthook

        def _thread_hook(args: Any) -> None:
            if args is None:
                _crash_diag("threading.excepthook chiamato con args=None")
                return
            try:
                current_exc_type = getattr(args, "exc_type", Exception)
                if current_exc_type is not None and issubclass(current_exc_type, (KeyboardInterrupt, SystemExit)):
                    if callable(previous_thread_hook):
                        previous_thread_hook(args)
                    return
            except Exception as interrupt_thread_error:
                _crash_diag(f"Errore controllo eccezione thread: {interrupt_thread_error}")

            try:
                thread_name = getattr(getattr(args, "thread", None), "name", "thread")
                current_exc_type = getattr(args, "exc_type", Exception)
                if current_exc_type is None:
                    current_exc_type = RuntimeError
                current_exc_value = getattr(args, "exc_value", Exception("Unknown thread exception"))
                if current_exc_value is None:
                    current_exc_value = RuntimeError("Unhandled thread exception without value")
                crash_path = _write_crash_report(
                    current_exc_type,
                    current_exc_value,
                    getattr(args, "exc_traceback", None),
                    thread_name=str(thread_name),
                )
                try:
                    err_name = getattr(current_exc_type, "__name__", str(current_exc_type))
                    logger.critical(
                        f"Crash thread non gestito. Dump: {crash_path}. {err_name}: {current_exc_value}",
                        "CRASH",
                    )  # type: ignore[name-defined]
                except Exception as logger_thread_error:
                    _crash_diag(f"Errore logger crash thread: {logger_thread_error}")
            except Exception as crash_log_error:
                _crash_diag(f"Impossibile scrivere crash log thread: {crash_log_error}")

            try:
                if callable(previous_thread_hook):
                    previous_thread_hook(args)
            except Exception as previous_thread_error:
                _crash_diag(f"Errore previous thread hook: {previous_thread_error}")

        threading.excepthook = _thread_hook

    _crash_hooks_installed = True


def _force_show_window(root: Any) -> None:
    """
    Forza la visualizzazione della finestra principale.
    Include workaround topmost temporaneo su Windows.
    """
    if root is None:
        return
    if not bool(root.winfo_exists()):
        return

    current_state = ""
    was_zoomed = False
    was_fullscreen = False
    try:
        current_state = str(root.state()).strip().lower()
        was_zoomed = current_state == "zoomed"
    except Exception as state_error:
        _crash_diag(f"Impossibile leggere stato finestra: {state_error}")
        current_state = ""
    try:
        was_fullscreen = bool(root.attributes("-fullscreen"))
    except Exception as fullscreen_error:
        _crash_diag(f"Impossibile leggere attributo fullscreen: {fullscreen_error}")
        was_fullscreen = False

    root.update_idletasks()
    try:
        root.deiconify()
    except Exception as deiconify_error:
        _crash_diag(f"Impossibile deiconify root: {deiconify_error}")
    # Non annulla uno stato giÃ  massimizzato/fullscreen.
    if not was_zoomed and not was_fullscreen:
        try:
            root.state("normal")
        except Exception as state_normal_error:
            _crash_diag(f"Impossibile impostare state normal: {state_normal_error}")
    elif was_zoomed:
        try:
            root.state("zoomed")
        except Exception as state_zoom_error:
            _crash_diag(f"Impossibile ripristinare state zoomed: {state_zoom_error}")
    try:
        root.lift()
        root.focus_force()
    except Exception as lift_error:
        _crash_diag(f"Impossibile lift/focus finestra: {lift_error}")

    try:
        root.attributes("-topmost", True)

        def _disable_topmost(window: Any = root) -> None:
            try:
                if window is not None and bool(window.winfo_exists()):
                    window.attributes("-topmost", False)
            except Exception as topmost_off_error:
                _crash_diag(f"Impossibile disattivare topmost: {topmost_off_error}")

        root.after(250, _disable_topmost)
    except Exception as topmost_on_error:
        _crash_diag(f"Impossibile attivare topmost temporaneo: {topmost_on_error}")


try:
    _install_icon_text_patch()
except Exception as icon_bootstrap_error:
    _append_icon_error("Bootstrap patch icone non riuscito", phase="icon_bootstrap", exc=icon_bootstrap_error)

# Import dei moduli locali
try:
    from src.modules.app_controller import AppController
    from src.modules.officina.officina_controller import OfficinaController
    from src.modules.biciclette.bici_restaurate_controller import BiciRestaurateController
    from src.gui.menu_handler import MenuHandler
    from src.gui.tab_manager import TabManager
    from src.gui.screen_manager import ScreenManager
    from src.services.window_manager import WindowManager, center_window
    from src.services.auto_optimizer import AutoOptimizer
    from src.gui.bici_restaurate_gui import BiciRestaurateGUI
    from src.controllers.riparazioni_controller import RiparazioniController
    from src.utils.icon_manager import IconManager
    from src.utils.logger import logger
    from src.utils.perf_logger import perf_counter_start, log_perf_elapsed
    from src.utils.error_handler import initialize_error_handler  # type: ignore
    from typing import Optional, Any as AnyType
    from src.utils.translations import translation_manager
    # Importa il sistema audio
    from src.audio import AudioDesignSystem
    # Importa il sistema di ottimizzazione
    from src.optimization import PerformanceOptimizer, get_cache_manager, get_lazy_loader
except ImportError as e:
    print(f"Errore nell'import dei moduli: {e}")
    print("Assicurati che la struttura del progetto sia corretta.")
    sys.exit(1)


class GestionaleApp:
    """Applicazione principale del gestionale biciclette (Nuova Architettura)"""

    # Annotazioni degli attributi principali per l'analisi statica
    _is_closing: bool
    app_controller: Any
    officina_controller: Any
    varianti_controller: Any
    modelli_controller: Any
    pricing_controller: Any
    bici_restaurate_controller: Any
    bici_artigianali_controller: Any
    bici_usate_controller: Any
    bici_ricondizionate_controller: Any
    inventario_controller: Any
    ordini_controller: Any
    riparazioni_controller: Any
    audio_design: Any
    performance_optimizer: Any
    cache_manager: Any
    lazy_loader: Any
    settings: Dict[str, Any]
    root: Any
    menu_handler: Any
    tab_manager: Optional[Any]
    screen_manager: Optional[Any]
    icon_manager: Any
    bici_restaurate_gui: Optional[Any]
    bici_artigianali_gui: Optional[Any]
    inventario_gui: Optional[Any]
    ordini_gui: Optional[Any]
    executor: Optional[Any]
    gui_loading_tasks: Optional[List[Tuple[str, Any, int]]]
    gui_cache: Dict[str, Any]
    cache_loaded: bool
    guida_manager: Optional[Any]
    nuovo_lavoro_controller: Optional[Any]
    biciclette_controller: Optional[Any]
    clienti_controller: Optional[Any]
    vendite_controller: Optional[Any]
    bluetooth_controller: Optional[Any]
    finanze_controller: Optional[Any]
    finance_profile_manager: Optional[Any]
    finance_module_controller: Optional[Any]
    search_entry: Optional[Any]
    prodotti_frame: Optional[Any]
    impostazioni_gui: Optional[Any]
    current_tab: Optional[str]
    main_frame: Optional[Any]
    tab_bar_frame: Optional[Any]
    tab_content_frame: Optional[Any]
    loading_frame: Optional[Any]
    loading_progress: Optional[Any]
    loading_status: Optional[Any]
    window_manager: Optional[Any]
    _background_label: Optional[Any]
    _background_original_image: Optional[Any]
    _background_ctk_image: Optional[Any]
    _background_image_path: str
    _background_last_size: Tuple[int, int]
    _background_refresh_job: Optional[str]
    _inventario_refresh_job: Optional[str]
    _startup_perf_t0: float
    _startup_perf_logged: bool
    _finanze_focus: Optional[str]
    _is_closing: bool
    _auto_backup_thread_started: bool
    auto_optimizer: Optional[Any]
    _auto_optimizer_started: bool

    def __init__(self) -> None:
        global _app_instance_active
        if _app_instance_active:
            raise RuntimeError("Istanza GestionaleApp gia attiva: avvio duplicato bloccato")
        _app_instance_active = True

        # Flag di chiusura
        self._is_closing: bool = False
        
        # Inizializza il logging
        logger.log_application_start("1.0.0")
        self._startup_perf_t0 = perf_counter_start()
        self._startup_perf_logged = False

        # Inizializza il controller principale
        self.app_controller = AppController("data")

        # Inizializza manager profili finanze (DB separati box/b2c)
        from src.modules.finanze.profile_manager import FinanceProfileManager
        self.finance_profile_manager = FinanceProfileManager(self.app_controller, data_dir="data")
        try:
            self.finance_profile_manager.switch_profile(self.finance_profile_manager.get_active_profile())
        except Exception as finance_profile_error:
            logger.warning(f"Inizializzazione profilo finanze non completa: {finance_profile_error}")
        self.finance_module_controller = None
        
        # Inizializza il controller officina
        self.officina_controller = OfficinaController("data")
        
        # Inizializza il controller varianti biciclette
        from src.modules.biciclette.varianti_bici_controller import VariantiBiciController
        self.varianti_controller = VariantiBiciController("data")
        
        # Inizializza il controller modelli biciclette
        from src.modules.biciclette.modelli_bici_controller import ModelliBiciController
        self.modelli_controller = ModelliBiciController("data")
        
        # Inizializza il controller pricing
        from src.modules.pricing.pricing_controller import PricingController
        self.pricing_controller = PricingController("data")
        
        # Inizializza il controller bici restaurate
        self.bici_restaurate_controller = BiciRestaurateController("data")
        
        # Inizializza il controller bici artigianali
        from src.modules.biciclette.bici_artigianali_controller import BiciArtigianaliController
        self.bici_artigianali_controller = BiciArtigianaliController("data")
        
        # Inizializza il controller bici usate
        from src.modules.biciclette.bici_usate_controller import BiciUsateController
        self.bici_usate_controller = BiciUsateController("data", self.app_controller)
        
        # Inizializza il controller bici ricondizionate
        from src.modules.biciclette.bici_ricondizionate_controller import BiciRicondizionateController
        self.bici_ricondizionate_controller = BiciRicondizionateController("data")
        
        # Inizializza il controller inventario
        from src.modules.inventario.inventario_controller import InventarioController
        self.inventario_controller = InventarioController("data")
        
        # Inizializza il controller ordini ricambi
        from src.modules.ordini.ordini_controller import OrdiniController
        self.ordini_controller = OrdiniController("data", inventario_controller=self.inventario_controller)
        
        # Inizializza il controller riparazioni
        self.riparazioni_controller = RiparazioniController()
        # Passa il controller inventario al controller riparazioni in modo sicuro
        try:
            self.riparazioni_controller.inventario_controller = self.inventario_controller
        except AttributeError:
            setattr(self.riparazioni_controller, 'inventario_controller', self.inventario_controller)
        
        # Inizializza il sistema audio
        self.audio_design = AudioDesignSystem()
        
        # Ripristina il monitoraggio performance.
        self.performance_optimizer = PerformanceOptimizer(enable_monitoring=True)
        self.cache_manager = get_cache_manager()
        self.lazy_loader = get_lazy_loader()

        # Carica le impostazioni iniziali
        self.settings = self.app_controller.impostazioni.get_all_impostazioni()
        self._initialize_icon_runtime()
        self.auto_optimizer = AutoOptimizer(
            data_dir=getattr(self.app_controller, "data_dir", "data"),
            settings=self.settings,
            save_setting=self._save_runtime_setting,
            project_root=current_dir,
        )
        self._auto_optimizer_started = False

        # Configurazione iniziale di customtkinter (compatibile con valori legacy)
        tema_raw = str(self.settings.get("tema", "light")).strip().lower()  # type: ignore
        tema_mode = {
            "system": "system",
            "sistema": "system",
            "light": "light",
            "chiaro": "light",
            "dark": "dark",
            "scuro": "dark",
        }.get(tema_raw, "light")
        ctk.set_appearance_mode(tema_mode)  # type: ignore
        color_theme_raw = str(self.settings.get("color_theme", "blue")).strip().lower()  # type: ignore
        color_theme_mode = {
            "blue": "blue",
            "blu": "blue",
            "default": "blue",
            "green": "green",
            "verde": "green",
            "dark-blue": "dark-blue",
            "dark_blue": "dark-blue",
            "darkblue": "dark-blue",
            "blu scuro": "dark-blue",
        }.get(color_theme_raw, "blue")
        ctk.set_default_color_theme(color_theme_mode)

        # Monkeypatch per assicurare che tutte le CTkToplevel si comportino
        # come finestre normali (ridimensionabili, chiudibili, minimizzabili)
        try:
            original_init = ctk.CTkToplevel.__init__  # type: ignore

            def patched_init(window_self: Any, *args: Any, **kwargs: Any) -> None:
                """Patch per CTkToplevel.__init__ per assicurare decorazioni normali"""
                original_init(window_self, *args, **kwargs)  # type: ignore
                try:
                    window_self.resizable(True, True)
                    window_self.wm_attributes("-toolwindow", False)
                    window_self.protocol('WM_DELETE_WINDOW', window_self.destroy)
                except Exception:
                    pass

            ctk.CTkToplevel.__init__ = patched_init  # type: ignore
        except Exception:
            pass

        # Crea la finestra principale
        log_step("1 BEFORE_ROOT_CREATE")
        self.root = ctk.CTk()
        log_step("2 ROOT_CREATED")
        try:
            self.root.withdraw()
        except Exception:
            pass
        log_step("ROOT_WITHDRAW_CALLED")
        self._install_gui_error_hook()
        self.window_manager = None
        self._background_label = None
        self._background_original_image = None
        self._background_ctk_image = None
        self._background_image_path = ""
        self._background_last_size = (0, 0)
        self._background_refresh_job = None
        self._inventario_refresh_job = None
        # Imposta titolo e pianifica stabilizzazione cornice su Windows
        try:
            self.root.title(f"{translation_manager.get_text('app.title')} v1.0")  # type: ignore
        except Exception:
            # In caso di qualsiasi problema, settiamo comunque il titolo
            try:
                self.root.title(f"{translation_manager.get_text('app.title')} v1.0")  # type: ignore
            except Exception:
                pass
        
        # Applica le impostazioni della finestra
        self._apply_window_settings()
        try:
            log_step(f"3 WINDOW_BASE_APPLIED geometry={self.root.winfo_geometry()}")
        except Exception:
            log_step("3 WINDOW_BASE_APPLIED")
        
        # Gestore per la chiusura della finestra con conferma
        try:
            self.root.protocol('WM_DELETE_WINDOW', self._on_close)
        except Exception:
            # Ambiente che non supporta protocol direttamente
            pass

        # Inizializza i gestori GUI
        self.menu_handler = MenuHandler(self.root, self)
        self.tab_manager = None  # SarÃ  inizializzato dopo la creazione dell'interfaccia
        self.screen_manager = None  # SarÃ  inizializzato dopo la creazione dell'interfaccia
        self.icon_manager = IconManager(self)

        # Inizializza le GUI come None (caricate in background)
        self.bici_restaurate_gui = None
        self.bici_artigianali_gui = None
        self.inventario_gui = None
        self.ordini_gui = None
        self.finanze_controller = None
        self.executor = None
        self.gui_loading_tasks = []
        self._is_closing = False
        self._mainloop_started = False
        self._auto_backup_thread_started = False
        self._finanze_focus = None
        self.guida_manager = None
        self._background_label = None
        self._background_original_image = None
        self._background_ctk_image = None
        self._background_image_path = ""
        self._background_last_size = (0, 0)
        self._background_refresh_job = None
        self._inventario_refresh_job = None
        
        # Inizializza il sistema di gestione errori
        backup_controller: Optional[AnyType] = getattr(self.app_controller, 'backup_progetto', None)
        initialize_error_handler(backup_controller)
        _install_global_crash_hooks()
        
        # Esegue il controllo backup senza bloccare l'apertura finestra
        schedule_backup = getattr(self, "_schedule_auto_backup_check", None)
        if callable(schedule_backup):
            schedule_backup()
        else:
            backup_thread = threading.Thread(
                target=self._check_auto_backup,
                name="backup-auto-startup-fallback",
                daemon=True
            )
            backup_thread.start()

        # Attributi per l'inventario (inizializzati quando necessario)
        self.search_entry = None
        self.prodotti_frame = None

        # Cache avanzata per le GUI
        self.gui_cache = {}
        self.cache_loaded = False
        
        # Inizializza il gestore delle guide
        try:
            from src.gui.guida_manager import GuidaManager
            self.guida_manager = GuidaManager(self)
        except Exception as e:
            logger.error(f"Errore inizializzazione guida_manager: {e}")
            self.guida_manager = None
        
        # Crea la barra menu
        self.menu_handler.create_menu_bar()

        # Imposta l'icona della finestra
        self.icon_manager.set_window_icon(self.root)

        # Crea l'interfaccia principale
        log_step("4 BEFORE_BUILD_UI")
        log_perf_elapsed("startup_before_ui", self._startup_perf_t0, stage="before_create_interface")
        self._create_interface()
        log_perf_elapsed("startup_after_ui", self._startup_perf_t0, stage="after_create_interface")
        log_step("5 AFTER_BUILD_UI")

        # Applica eventuale sfondo personalizzato salvato
        saved_background = str(self.settings.get("background_image_path", "")).strip()  # type: ignore
        if saved_background:
            self.apply_background_image(saved_background)

        # Registra contesto app per le route del modulo Finanze
        try:
            from src.modules.finanze.routes import register_app_context
            register_app_context(self)
        except Exception as register_finance_error:
            logger.warning(f"Registrazione contesto finanze non disponibile: {register_finance_error}")

        # Inizializza i controller che dipendono dalla UI (DOPO _create_interface)
        from src.controllers.nuovo_lavoro_controller import NuovoLavoroController
        from src.controllers.biciclette_controller import BicicletteController
        from src.controllers.clienti_controller import ClientiController
        from src.controllers.vendite_controller import VenditeController
        self.nuovo_lavoro_controller = NuovoLavoroController(self)
        self.biciclette_controller = BicicletteController(self)
        self.clienti_controller = ClientiController(self)
        self.vendite_controller = VenditeController(self)
        if not hasattr(self, "bluetooth_controller"):
            self.bluetooth_controller = None
        self.finanze_controller = None

        # Centra la finestra
        self._center_window()
        
        # Caricamento progressivo delle GUI (piÃ¹ veloce)
        self._load_guis_progressively()
        
        # Mostra indicatore di caricamento
        self._show_loading_indicator()

        # Stabilizza la cornice solo dopo che la UI Ã¨ pronta
        self._schedule_window_chrome_stabilization()
        log_perf_elapsed("startup_post_init", self._startup_perf_t0, stage="post_init")


    def _load_guis_progressively(self):
        """Carica le GUI progressivamente sul thread principale."""
        try:
            # Le GUI Tkinter vanno create solo nel main thread.
            
            # Caricamento progressivo senza ThreadPool (thread-safe per Tkinter).
            
            # Lista delle GUI da caricare con prioritÃ 
            self.gui_loading_tasks = [
                ("inventario", self._load_inventario_gui, 250),
                ("bici_restaurate", self._load_bici_restaurate_gui, 300),
                ("bici_artigianali", self._load_bici_artigianali_gui, 350)
            ]
            
            # Avvia il caricamento asincrono
            self._start_async_loading()
            
        except Exception as e:
            logger.error(f"Errore avvio caricamento progressivo: {e}")
    
    def _start_async_loading(self) -> None:
        """Avvia il caricamento progressivo non bloccante delle GUI."""
        try:
            if not self.gui_loading_tasks:
                logger.warning("Nessuna GUI da caricare")
                return
            
            # Carica le GUI in parallelo con prioritÃ 
            self.root.after(250, lambda: self._load_gui_task(0))
            
        except Exception as e:
            logger.error(f"Errore avvio caricamento asincrono: {str(e)}")
    
    
    def _load_gui_task(self, task_index: int) -> None:
        """Carica una GUI alla volta per mantenere l'avvio fluido."""
        try:
            if getattr(self, "_is_closing", False):
                return

            if not self.gui_loading_tasks or task_index >= len(self.gui_loading_tasks):
                self.root.after(350, self._hide_loading_indicator)
                return

            gui_name, load_func, delay_ms = self.gui_loading_tasks[task_index]
            try:
                loaded = load_func()
                if loaded is False:
                    logger.error(f"❌ {gui_name} fallita: load_failed")
                else:
                    logger.info(f"🎯 {gui_name} completata")
            except Exception as load_error:
                logger.error(f"❌ {gui_name} fallita: {str(load_error)}")

            self.root.after(delay_ms, lambda i=task_index + 1: self._load_gui_task(i))
        except Exception as e:
            logger.error(f"Errore caricamento progressivo GUI: {str(e)}")

    def _load_gui_with_priority(self, gui_name: str, load_func: Callable[[], Any], priority: int) -> Tuple[str, str]:
        """Carica una GUI con priorità specifica"""
        try:
            if getattr(self, '_is_closing', False):
                return (gui_name, "cancelled")

            time.sleep(0.1 * priority)

            if getattr(self, '_is_closing', False):
                return (gui_name, "cancelled")
            
            loaded: Any = load_func()
            if loaded is False:
                return (gui_name, "error:load_failed")
            
            logger.info(f"✅ {gui_name} caricata con priorità {priority}")
            return (gui_name, "success")
            
        except Exception as e:
            logger.error(f"❌ Errore caricamento {gui_name}: {str(e)}")
            return (gui_name, f"error:{str(e)}")
    
    def _monitor_loading_futures(self, futures: List[Tuple[str, Any]]) -> None:
        """Monitora il completamento delle GUI in caricamento"""
        try:
            completed: int = 0
            failed: int = 0
            pending: int = 0
            
            for gui_name, future in futures:
                try:
                    if not getattr(future, 'done', lambda: False)():
                        pending += 1
                        continue

                    result: Tuple[str, str] = getattr(future, 'result', lambda: (gui_name, "error:no_result"))()
                    if result[1] == "success":
                        completed += 1
                        logger.info(f"🎯 {result[0]} completata")
                    elif result[1] != "cancelled":
                        failed += 1
                        logger.error(f"❌ {result[0]} fallita: {result[1]}")
                except Exception as ex:
                    logger.error(f"Errore verifica future {gui_name}: {str(ex)}")
                    failed += 1
            
            # Se il caricamento Ã¨ terminato, nascondi l'indicatore
            if pending == 0:
                self.root.after(500, self._hide_loading_indicator)
                if failed == 0:
                    logger.info("🚀 Tutte le GUI caricate con successo!")
                else:
                    logger.warning(f"Caricamento GUI completato con {failed} errori")
            else:
                # Riprogramma il controllo
                self.root.after(200, lambda f=futures: self._monitor_loading_futures(f))  # type: ignore
                
        except Exception as e:
            logger.error(f"Errore monitoraggio futures: {str(e)}")
            # Riprogramma comunque il controllo
            self.root.after(1000, lambda f=futures: self._monitor_loading_futures(f))  # type: ignore
    
    def _load_inventario_gui(self):
        """Carica la GUI inventario con caching intelligente"""
        try:
            if self._is_closing:
                return False

            # Verifica che l'oggetto sia completamente inizializzato
            if not hasattr(self, 'gui_cache'):
                self.gui_cache = {}
            
            if not hasattr(self, 'inventario_gui') or self.inventario_gui is None:
                # Controlla la cache
                if 'inventario' in self.gui_cache:
                    self.inventario_gui = self.gui_cache['inventario']
                    logger.info("✅ GUI Inventario caricata dalla cache")
                else:
                    from src.gui.inventario_gui import InventarioGUI
                    self.inventario_gui = InventarioGUI(self, getattr(self, "guida_manager", None))
                    # Salva nella cache
                    self.gui_cache['inventario'] = self.inventario_gui
                    logger.info("✅ GUI Inventario caricata in background")
            return True
        except Exception as e:
            logger.error(f"❌ inventario fallita: {e}")
            return False
    
    def _load_bici_restaurate_gui(self):
        """Carica la GUI bici restaurate con caching intelligente"""
        try:
            if self._is_closing:
                return False

            # Verifica che l'oggetto sia completamente inizializzato
            if not hasattr(self, 'gui_cache'):
                self.gui_cache = {}
            
            if not hasattr(self, 'bici_restaurate_gui') or self.bici_restaurate_gui is None:
                # Controlla la cache
                if 'bici_restaurate' in self.gui_cache:
                    self.bici_restaurate_gui = self.gui_cache['bici_restaurate']
                    logger.info("✅ GUI Bici Restaurate caricata dalla cache")
                else:
                    self.bici_restaurate_gui = BiciRestaurateGUI(self.root, self.bici_restaurate_controller, self)
                    # Salva nella cache
                    self.gui_cache['bici_restaurate'] = self.bici_restaurate_gui
                    logger.info("✅ GUI Bici Restaurate caricata in background")
            return True
        except Exception as e:
            logger.error(f"❌ bici_restaurate fallita: {e}")
            return False
    
    def _load_bici_artigianali_gui(self):
        """Carica la GUI bici artigianali con caching intelligente"""
        try:
            if self._is_closing:
                return False

            # Verifica che l'oggetto sia completamente inizializzato
            if not hasattr(self, 'gui_cache'):
                self.gui_cache = {}
            
            if not hasattr(self, 'bici_artigianali_gui') or self.bici_artigianali_gui is None:
                # Controlla la cache
                if 'bici_artigianali' in self.gui_cache:
                    self.bici_artigianali_gui = self.gui_cache['bici_artigianali']
                    logger.info("✅ GUI Bici Artigianali caricata dalla cache")
                else:
                    from src.gui.bici_artigianali_gui import BiciArtigianaliGUI
                    self.bici_artigianali_gui = BiciArtigianaliGUI(self.root, self.bici_artigianali_controller, self)
                    # Salva nella cache
                    self.gui_cache['bici_artigianali'] = self.bici_artigianali_gui
                    logger.info("✅ GUI Bici Artigianali caricata in background")
            return True
        except Exception as e:
            logger.error(f"❌ bici_artigianali fallita: {e}")
            return False
    
    
    def _show_loading_indicator(self):
        """Mostra un indicatore di caricamento visivo"""
        try:
            # Frame per l'indicatore di caricamento
            self.loading_frame = ctk.CTkFrame(self.root, fg_color="transparent")
            self.loading_frame.place(relx=0.5, rely=0.5, anchor="center")
            
            # Titolo
            loading_title = ctk.CTkLabel(
                self.loading_frame,
                text="🚀 Caricamento in corso...",
                font=ctk.CTkFont(size=18, weight="bold")
            )
            loading_title.pack(pady=20)  # type: ignore
            
            # Barra di progresso
            self.loading_progress = ctk.CTkProgressBar(
                self.loading_frame,
                width=300,
                height=20
            )
            self.loading_progress.pack(pady=10)  # type: ignore
            self.loading_progress.set(0)
            
            # Testo di stato
            self.loading_status = ctk.CTkLabel(
                self.loading_frame,
                text="Inizializzazione componenti...",
                font=ctk.CTkFont(size=12)
            )
            self.loading_status.pack(pady=10)  # type: ignore
            
            # Avvia l'animazione
            self._animate_loading()
            
        except Exception as e:
            logger.error(f"Errore creazione indicatore caricamento: {e}")
    
    def _animate_loading(self) -> None:
        """Anima l'indicatore di caricamento"""
        try:
            if hasattr(self, 'loading_progress') and self.loading_progress is not None:
                # Incrementa la barra di progresso
                current_value: float = self.loading_progress.get()  # type: ignore
                if current_value < 0.9:
                    new_value: float = current_value + 0.1
                    self.loading_progress.set(new_value)
                    
                    # Aggiorna il testo di stato
                    if hasattr(self, 'loading_status') and self.loading_status is not None:
                        if new_value < 0.3:
                            self.loading_status.configure(text="Caricamento inventario...")
                        elif new_value < 0.6:
                            self.loading_status.configure(text="Caricamento bici restaurate...")
                        elif new_value < 0.9:
                            self.loading_status.configure(text="Caricamento bici artigianali...")
                        else:
                            self.loading_status.configure(text="Completamento...")
                    
                    # Riprogramma l'animazione
                    self.root.after(200, self._animate_loading)
                else:
                    # Nasconde l'indicatore quando completo
                    self.root.after(500, self._hide_loading_indicator)
                    
        except Exception as e:
            logger.error(f"Errore animazione caricamento: {e}")
    
    def _hide_loading_indicator(self) -> None:
        """Nasconde l'indicatore di caricamento"""
        try:
            if hasattr(self, 'loading_frame') and self.loading_frame is not None:
                self.loading_frame.destroy()
                del self.loading_frame
                
            if hasattr(self, 'loading_progress') and self.loading_progress is not None:
                del self.loading_progress
                
            if hasattr(self, 'loading_status') and self.loading_status is not None:
                del self.loading_status
                
            logger.info("✅ Indicatore di caricamento rimosso")
            
        except Exception as e:
            logger.error(f"Errore rimozione indicatore: {e}")

    def _log_startup_ready(self) -> None:
        """Registra il tempo startup quando la UI e' pronta a schermo."""
        if getattr(self, "_startup_perf_logged", False):
            return
        self._startup_perf_logged = True
        log_perf_elapsed("startup_ui_ready", self._startup_perf_t0, stage="ui_ready")

    def _refresh_inventario_table(self) -> None:
        """Aggiorna la tabella inventario quando la finestra viene ridimensionata"""
        try:
            if hasattr(self, 'inventario_gui') and self.inventario_gui is not None:
                if hasattr(self.inventario_gui, 'refresh_table'):
                    self.inventario_gui.refresh_table()
                elif hasattr(self.inventario_gui, 'update'):
                    self.inventario_gui.update()
        except Exception as e:
            logger.error(f"Errore refresh inventario: {str(e)}")

    def _get_window_scaling_factor(self) -> float:
        """Restituisce il fattore di scaling finestra di CustomTkinter."""
        try:
            if hasattr(self.root, "_get_window_scaling"):
                scale = float(self.root._get_window_scaling())
                if scale > 0:
                    return scale
        except Exception:
            pass
        return 1.0

    def _get_geometry_units(self) -> Tuple[int, int]:
        """Legge larghezza/altezza correnti in unità geometry (non pixel reali)."""
        try:
            size_part = self.root.geometry().split("+")[0]
            width_str, height_str = size_part.split("x")
            return int(width_str), int(height_str)
        except Exception:
            scale = self._get_window_scaling_factor()
            width_units = max(1, int(self.root.winfo_width() / scale))
            height_units = max(1, int(self.root.winfo_height() / scale))
            return width_units, height_units

    def apply_color_theme(self, theme_name: str) -> bool:
        """Applica il tema colore globale di CustomTkinter."""
        try:
            theme_raw = str(theme_name).strip().lower()
            theme_value = {
                "blue": "blue",
                "blu": "blue",
                "default": "blue",
                "green": "green",
                "verde": "green",
                "dark-blue": "dark-blue",
                "dark_blue": "dark-blue",
                "darkblue": "dark-blue",
                "blu scuro": "dark-blue",
            }.get(theme_raw)
            if not theme_value:
                return False
            ctk.set_default_color_theme(theme_value)
            self.settings["color_theme"] = theme_value
            self.root.update_idletasks()
            return True
        except Exception as e:
            logger.error(f"Errore applicazione tema colore '{theme_name}': {e}")
            return False

    def _resolve_background_path(self, background_path: str) -> Optional[str]:
        """Risoluzione robusta del percorso sfondo (assoluto o relativo)."""
        raw_path = str(background_path).strip()
        if not raw_path:
            return None

        # Percorso assoluto
        if os.path.isabs(raw_path) and os.path.exists(raw_path):
            return raw_path

        # Percorso relativo al progetto
        project_relative = os.path.join(current_dir, raw_path)
        if os.path.exists(project_relative):
            return project_relative

        return None

    def clear_background_image(self) -> None:
        """Rimuove lo sfondo personalizzato."""
        try:
            if self._background_label is not None:
                self._background_label.destroy()
            self._background_label = None
            self._background_original_image = None
            self._background_ctk_image = None
            self._background_image_path = ""
            self._background_last_size = (0, 0)
            self.settings["background_image_path"] = ""
        except Exception as e:
            logger.error(f"Errore rimozione sfondo personalizzato: {e}")

    def _refresh_background_image(self) -> None:
        """Aggiorna lo sfondo in base alle dimensioni correnti della finestra."""
        if self._background_label is None or self._background_original_image is None or PILImage is None:
            return

        try:
            width = max(1, int(self.root.winfo_width()))
            height = max(1, int(self.root.winfo_height()))

            if width < 80 or height < 80:
                return

            if self._background_last_size == (width, height):
                return

            resized = self._background_original_image.resize((width, height), PILImage.Resampling.LANCZOS)
            self._background_ctk_image = ctk.CTkImage(light_image=resized, dark_image=resized, size=(width, height))
            self._background_label.configure(image=self._background_ctk_image, text="")
            self._background_label.place(relx=0, rely=0, relwidth=1, relheight=1)
            self._background_label.lower()
            self._background_last_size = (width, height)
        except Exception as e:
            logger.error(f"Errore refresh sfondo personalizzato: {e}")

    def apply_background_image(self, background_path: str) -> bool:
        """Applica uno sfondo personalizzato da file immagine."""
        if PILImage is None:
            logger.warning("Pillow non disponibile: sfondo personalizzato non applicabile")
            return False

        resolved_path = self._resolve_background_path(background_path)
        if not resolved_path:
            return False

        try:
            image = PILImage.open(resolved_path).convert("RGB")
            self._background_original_image = image
            self._background_image_path = resolved_path
            self.settings["background_image_path"] = resolved_path

            if self._background_label is None:
                self._background_label = ctk.CTkLabel(self.root, text="", fg_color="transparent")

            self._refresh_background_image()
            return True
        except Exception as e:
            logger.error(f"Errore applicazione sfondo personalizzato '{background_path}': {e}")
            return False

    def _parse_window_size_setting(self, window_size: Any) -> Optional[Tuple[int, int]]:
        """Converte una stringa tipo '1024x768' in larghezza/altezza pixel."""
        try:
            from src.services.window_manager import parse_window_size
            parsed = parse_window_size(window_size)
            if parsed:
                return parsed
        except Exception:
            pass

        try:
            raw = str(window_size).strip().lower()
            if "x" not in raw:
                return None
            width_str, height_str = raw.split("x", 1)
            width = int(width_str.strip())
            height = int(height_str.strip())
            if width <= 0 or height <= 0:
                return None
            return width, height
        except Exception:
            return None

    def _save_runtime_setting(self, key: str, value: Any) -> None:
        """Salva impostazioni runtime (DB + cache locale) in modo sicuro."""
        value_str = str(value)
        self.settings[key] = value_str
        try:
            self.app_controller.impostazioni.set_impostazione(key, value_str)
        except Exception as e:
            logger.debug(f"Impossibile salvare impostazione runtime '{key}': {e}")

    def apply_window_size(self, window_size: str, center: bool = True) -> bool:
        """Applica una dimensione finestra in pixel reali (es. 1024x768)."""
        try:
            manager = getattr(self, "window_manager", None)
            if manager is not None:
                return bool(manager.apply_window_size(window_size, center=center))
        except Exception as e:
            logger.error(f"Errore applicazione dimensione finestra '{window_size}': {e}")
            return False
        return False

    def apply_window_preferences(self, window_preset: str, start_fullscreen: bool, persist: bool = False) -> bool:
        """Applica preset + stato fullscreen tramite WindowManager centralizzato."""
        manager = getattr(self, "window_manager", None)
        if manager is None:
            return False
        try:
            return bool(manager.apply_window_preferences(window_preset, bool(start_fullscreen), persist=persist))
        except Exception as e:
            logger.error(f"Errore applicazione preferenze finestra: {e}")
            return False

    def restore_recommended_window_size(self, persist: bool = False) -> bool:
        """Ripristina la dimensione consigliata 1280x720."""
        manager = getattr(self, "window_manager", None)
        if manager is None:
            return False
        try:
            return bool(manager.restore_recommended(persist=persist))
        except Exception as e:
            logger.error(f"Errore ripristino dimensione consigliata: {e}")
            return False

    def toggle_fullscreen(self) -> None:
        manager = getattr(self, "window_manager", None)
        if manager is None:
            return
        try:
            manager.toggle_fullscreen()
        except Exception as e:
            logger.error(f"Errore toggle fullscreen: {e}")

    def exit_fullscreen(self) -> None:
        manager = getattr(self, "window_manager", None)
        if manager is None:
            return
        try:
            manager.exit_fullscreen()
        except Exception as e:
            logger.error(f"Errore uscita fullscreen: {e}")

    def refresh_dashboard_banner(self) -> None:
        """Aggiorna il banner dashboard se la dashboard è attiva."""
        try:
            screen_manager = getattr(self, "screen_manager", None)
            if screen_manager is not None and hasattr(screen_manager, "refresh_dashboard_banner"):
                screen_manager.refresh_dashboard_banner()
        except Exception as e:
            logger.error(f"Errore refresh banner dashboard: {e}")

    def _refresh_dashboard_layout(self) -> None:
        """Refresh layout leggero della dashboard principale."""
        try:
            screen_manager = getattr(self, "screen_manager", None)
            if screen_manager is not None and hasattr(screen_manager, "force_layout_settle"):
                screen_manager.force_layout_settle(attempt=0)
            elif screen_manager is not None and hasattr(screen_manager, "refresh_layout"):
                screen_manager.refresh_layout()
        except Exception as e:
            logger.debug(f"Refresh layout dashboard non eseguito: {e}")

    def _schedule_dashboard_first_layout_settle(self) -> None:
        """Doppio pass layout dopo deiconify per evitare compressione al primo avvio."""
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        try:
            self.root.after(50, self._refresh_dashboard_layout)
            self.root.after(150, self._refresh_dashboard_layout)
            self.root.after(250, self.refresh_dashboard_banner)
            self.root.after(600, self.refresh_dashboard_banner)
        except Exception as e:
            logger.debug(f"Scheduling dashboard settle non disponibile: {e}")

    def _schedule_window_chrome_stabilization(self) -> None:
        """Programma una stabilizzazione della cornice finestra su Windows."""
        try:
            if sys.platform == "win32":
                self.root.after(120, self._stabilize_window_chrome)
        except Exception:
            # Se non disponibile, si continua senza fix dedicata
            pass

    def _stabilize_window_chrome(self) -> None:
        """Forza il ridisegno della cornice per evitare barra titolo tagliata."""
        try:
            if sys.platform != "win32":
                return

            if getattr(self, "_is_closing", False):
                return

            manager = getattr(self, "window_manager", None)
            if manager is not None and getattr(manager, "is_fullscreen", False):
                return

            self.root.update_idletasks()

            scale = self._get_window_scaling_factor()
            width_units, height_units = self._get_geometry_units()
            width: int = max(1, int(width_units * scale))
            height: int = max(1, int(height_units * scale))
            x_pos: int = self.root.winfo_x()
            y_pos: int = self.root.winfo_y()
            screen_width: int = self.root.winfo_screenwidth()
            screen_height: int = self.root.winfo_screenheight()

            # Se la finestra non Ã¨ ancora davvero mappata, riprova una sola volta piÃ¹ tardi.
            if width < 100 or height < 100:
                self.root.after(120, self._stabilize_window_chrome)
                return

            # Mantieni dimensioni/posizione sempre entro i limiti dello schermo.
            width = min(width, max(420, screen_width - 80))
            height = min(height, max(420, screen_height - 120))
            x_pos = max(0, min(x_pos, max(0, screen_width - width)))
            y_pos = max(0, min(y_pos, max(0, screen_height - height)))

            width_units = max(1, int(width / scale))
            height_units = max(1, int(height / scale))

            # Micro-resize automatico: riproduce il comportamento del resize manuale
            # senza forzare gli stili Win32 (evita la doppia barra titolo).
            self.root.geometry(f"{width_units + 1}x{height_units + 1}+{x_pos}+{y_pos}")
            self.root.after(
                30,
                lambda w=width_units, h=height_units, x=x_pos, y=y_pos: self.root.geometry(f"{w}x{h}+{x}+{y}")
            )

        except Exception as e:
            logger.debug(f"Stabilizzazione cornice non applicata: {str(e)}")

    def _initialize_icon_runtime(self) -> None:
        """
        Inizializza controllo icone:
        - normalizzazione testo mojibake (emoji/font fallback)
        - validazione eventuale font icone configurato.
        """
        try:
            _install_icon_text_patch()
        except Exception as icon_patch_error:
            _append_icon_error(
                "Impossibile installare patch normalizzazione testo icone",
                phase="icon_runtime",
                exc=icon_patch_error,
            )

        icon_font_path = str(self.settings.get("icon_font_path", "")).strip()  # type: ignore
        if not icon_font_path:
            _append_icon_error(
                "Font icone non configurato: uso fallback emoji/testo.",
                phase="icon_font_check",
            )
            return

        try:
            normalized_path = icon_font_path.replace("/", os.sep).replace("\\", os.sep)
            if os.path.isabs(normalized_path):
                resolved_font_path = normalized_path
            else:
                resolved_font_path = os.path.join(current_dir, normalized_path)
            if not os.path.exists(resolved_font_path):
                _append_icon_error(
                    f"Font icone non trovato: {resolved_font_path}. Fallback testo/emoji attivo.",
                    phase="icon_font_check",
                )
        except Exception as icon_check_error:
            _append_icon_error(
                "Errore durante il controllo font icone",
                phase="icon_font_check",
                exc=icon_check_error,
            )

    def _install_gui_error_hook(self) -> None:
        """Instrada errori callback Tkinter su logs/GUI_ERRORS.txt."""
        try:
            try:
                os.makedirs(os.path.join(current_dir, "logs"), exist_ok=True)
                with open(_gui_errors_path, "a", encoding="utf-8"):
                    pass
            except Exception:
                pass

            def _report_callback_exception(exc_type: Any, exc_value: Any, exc_traceback: Any) -> None:
                _append_gui_error("report_callback_exception", exc_type, exc_value, exc_traceback)
                try:
                    logger.error(f"Errore GUI non gestito: {exc_type.__name__}: {exc_value}")
                except Exception:
                    pass

            self.root.report_callback_exception = _report_callback_exception  # type: ignore[method-assign]
            log_step("GUI_ERROR_HOOK_INSTALLED")
        except Exception as gui_hook_error:
            log_step(f"GUI_ERROR_HOOK_ERROR: {gui_hook_error}")

    def _apply_window_settings(self) -> None:
        """Applica le impostazioni della finestra all'avvio tramite WindowManager."""
        try:
            # Mantiene root responsiva.
            self.root.grid_rowconfigure(0, weight=1)
            self.root.grid_columnconfigure(0, weight=1)

            self.window_manager = WindowManager(
                root=self.root,
                settings=self.settings,
                save_setting=self._save_runtime_setting,
                on_configure=self._on_window_resize,
            )
            self.window_manager.initialize(show_window=False)

            # Applica il nome azienda al titolo
            nome_azienda = self.settings.get('nome_azienda', '').strip()  # type: ignore
            if nome_azienda:
                self.root.title(f"Gestionale Biciclette - {nome_azienda} v1.0")

        except Exception as e:
            print(f"❌ Errore nell'applicazione delle impostazioni finestra: {e}")

    def _on_window_resize(self, event: Any) -> None:
        """Gestisce il ridimensionamento della finestra per mantenere il layout responsive"""
        try:
            if event is not None and getattr(event, "widget", None) is not self.root:
                return

            self._schedule_background_refresh()

            # Se siamo nella tab inventario, aggiorna la tabella.
            if hasattr(self, 'current_tab') and self.current_tab == "inventario":
                self._schedule_inventario_refresh()

        except Exception as e:
            logger.error(f"Errore nel ridimensionamento finestra: {str(e)}")

    def _schedule_background_refresh(self) -> None:
        """Debounce refresh sfondo per evitare redraw ripetuti in resize."""
        try:
            if self._background_refresh_job is not None:
                self.root.after_cancel(self._background_refresh_job)
            self._background_refresh_job = self.root.after(180, self._run_background_refresh)
        except Exception:
            self._background_refresh_job = None
            self._refresh_background_image()

    def _run_background_refresh(self) -> None:
        self._background_refresh_job = None
        self._refresh_background_image()

    def _schedule_inventario_refresh(self) -> None:
        """Debounce refresh inventario durante il resize finestra."""
        try:
            if self._inventario_refresh_job is not None:
                self.root.after_cancel(self._inventario_refresh_job)
            self._inventario_refresh_job = self.root.after(220, self._run_inventario_refresh)
        except Exception:
            self._inventario_refresh_job = None
            self._refresh_inventario_table()

    def _run_inventario_refresh(self) -> None:
        self._inventario_refresh_job = None
        self._refresh_inventario_table()

    def _on_close(self) -> None:
        """Chiede conferma all'utente prima di chiudere l'applicazione."""
        global _app_instance_active
        try:
            conferma = messagebox.askokcancel(
                "Conferma uscita",
                "Sei sicuro di voler chiudere il gestionale?"
            )
            if conferma:
                self._is_closing = True
                try:
                    logger.info("Chiusura applicazione richiesta dall'utente")
                except Exception:
                    pass
                try:
                    bluetooth_controller = getattr(self, "bluetooth_controller", None)
                    if bluetooth_controller is not None and hasattr(bluetooth_controller, "shutdown"):
                        bluetooth_controller.shutdown()
                except Exception as bluetooth_error:
                    logger.warning(f"Errore durante shutdown Bluetooth: {bluetooth_error}")
                try:
                    if self.executor is not None:
                        self.executor.shutdown(wait=False, cancel_futures=True)
                        self.executor = None
                except Exception as executor_error:
                    logger.warning(f"Errore durante la chiusura del caricamento background: {executor_error}")
                try:
                    optimizer = getattr(self, "auto_optimizer", None)
                    if optimizer is not None and hasattr(optimizer, "shutdown"):
                        optimizer.shutdown(timeout=1.0)
                except Exception as optimizer_error:
                    logger.warning(f"Errore durante shutdown AutoOptimizer: {optimizer_error}")
                try:
                    if self._background_refresh_job is not None:
                        self.root.after_cancel(self._background_refresh_job)
                        self._background_refresh_job = None
                    if self._inventario_refresh_job is not None:
                        self.root.after_cancel(self._inventario_refresh_job)
                        self._inventario_refresh_job = None
                except Exception:
                    pass
                try:
                    self.root.destroy()
                except Exception:
                    try:
                        self.root.quit()
                    except Exception:
                        pass
                _app_instance_active = False
        except Exception:
            # Se qualcosa va storto, forziamo la chiusura
            try:
                self.root.destroy()
            except Exception:
                pass
            _app_instance_active = False

    def _chiudi_tab_inventario(self) -> None:
        """Chiude la tab inventario e torna al menu principale"""
        try:
            # Chiude la tab inventario
            if hasattr(self, 'tab_manager') and self.tab_manager:
                self.tab_manager.close_tab("inventario")  # type: ignore
            
            # Torna alla dashboard principale
            if hasattr(self, 'screen_manager') and self.screen_manager:
                self.screen_manager.show_dashboard()  # type: ignore
                
        except Exception as e:
            logger.error(f"Errore nella chiusura della tab inventario: {str(e)}")

    def _mostra_guida_inventario(self):
        """Mostra la guida per l'inventario"""
        guida_manager = getattr(self, "guida_manager", None)
        if guida_manager:
            guida_manager.mostra_guida_inventario()

    def _schedule_auto_backup_check(self) -> None:
        """Programma il controllo backup senza bloccare l'apertura."""
        try:
            self.root.after(800, self._run_auto_backup_in_background)
        except Exception:
            self._run_auto_backup_in_background()

    def _run_auto_backup_in_background(self) -> None:
        """Esegue il controllo backup su thread separato."""
        try:
            if getattr(self, "_auto_backup_thread_started", False):
                return

            self._auto_backup_thread_started = True
            backup_thread = threading.Thread(
                target=self._check_auto_backup,
                name="backup-auto-startup",
                daemon=True
            )
            backup_thread.start()
        except Exception as e:
            logger.error(f"Errore avvio backup automatico in background: {str(e)}")

    def _start_auto_optimizer(self) -> None:
        """Avvia l'auto-optimizer in background dopo la visualizzazione UI."""
        try:
            if getattr(self, "_auto_optimizer_started", False):
                return

            optimizer = getattr(self, "auto_optimizer", None)
            if optimizer is None:
                return

            started = bool(optimizer.run_startup_tasks_async())
            if started:
                self._auto_optimizer_started = True
                logger.info("Auto-optimization avviata in background", "OPTIMIZER")
            else:
                logger.debug("Auto-optimization già in esecuzione", "OPTIMIZER")
        except Exception as optimizer_error:
            logger.error(
                f"Errore avvio auto-optimization: {optimizer_error}",
                "OPTIMIZER",
                optimizer_error,
            )

    def _check_auto_backup(self):
        """Verifica e esegue backup automatico se necessario + prima creazione se non esiste"""
        try:
            # === PRIMA CREAZIONE: Verifica se esiste almeno un backup valido ===
            backup_dir = os.path.join(self.app_controller.backup_progetto.data_dir, 'backup_progetto')
            has_valid_backup = False
            
            if os.path.exists(backup_dir):
                # Verifica se ci sono file .zip validi (non corrotti)
                for file in os.listdir(backup_dir):
                    if file.endswith('.zip'):
                        file_path = os.path.join(backup_dir, file)
                        try:
                            # Valida il file zip
                            if zipfile.is_zipfile(file_path) and os.path.getsize(file_path) > 1000:
                                has_valid_backup = True
                                logger.info(f"✅ Backup valido trovato: {file}", "BACKUP_AUTO")
                                break
                        except Exception:
                            pass
            
            # Se non esiste backup valido, creane uno subito
            if not has_valid_backup:
                logger.info("📦 Nessun backup valido trovato. Creazione backup iniziale...", "BACKUP_AUTO")
                first_backup = self.app_controller.backup_progetto.crea_backup_progetto("automatico", "Backup iniziale creazione progetto")
                if first_backup['successo']:
                    logger.info(f"✅ Backup iniziale creato: {os.path.basename(first_backup['percorso_file'])}", "BACKUP_AUTO")
                else:
                    logger.warning(f"⚠️ Errore creazione backup iniziale: {first_backup['messaggio']}", "BACKUP_AUTO")
            
            # === CONTROLLO INTEGRITÃ€ E RIPRISTINO AUTOMATICO ===
            # Verifica integritÃ  del progetto
            verifica = self.app_controller.backup_progetto.verifica_integrita_progetto()
            if verifica['successo'] and (verifica['file_mancanti'] > 0 or verifica['file_corotti'] > 0):
                logger.warning(f"⚠️ Problemi di integrità: {verifica['file_mancanti']} mancanti, {verifica['file_corotti']} corrotti", "INTEGRITY")
                
                # Auto-riparazione se abilitata
                if self.app_controller.backup_progetto.get_configurazione('auto_riparazione', 'true').lower() == 'true':
                    logger.info("🔧 Avvio auto-riparazione file mancanti/corrotti...", "AUTO_REPAIR")
                    repair_result = self.app_controller.backup_progetto.auto_ripara_file_mancanti()
                    if repair_result['successo'] and repair_result['file_riparati'] > 0:
                        logger.info(f"✅ Auto-riparazione completata: {repair_result['file_riparati']} file riparati", "AUTO_REPAIR")
                    elif not repair_result['successo']:
                        logger.error(f"❌ Auto-riparazione fallita: {repair_result.get('messaggio', 'Errore sconosciuto')}", "AUTO_REPAIR")
            
            # === BACKUP AUTOMATICO REGOLARE ===
            # Verifica se il backup automatico Ã¨ abilitato
            if self.app_controller.backup_progetto.is_backup_automatico_abilitato():
                # Esegue backup automatico
                result = self.app_controller.backup_progetto.esegui_backup_automatico()
                
                if result['successo']:
                    logger.info(f"✅ Backup automatico eseguito: {result['percorso_file']}", "BACKUP_AUTO")
                else:
                    logger.info(f"ℹ️ Backup automatico non necessario: {result['messaggio']}", "BACKUP_AUTO")
            
            # === PULIZIA AUTOMATICA ===
            # Pulizia automatica duplicati se abilitata
            if self.app_controller.backup_progetto.get_configurazione('pulizia_automatica_duplicati', 'false').lower() == 'true':
                cleanup_result = self.app_controller.backup_progetto.pulisci_file_duplicati_e_eccesso()
                if cleanup_result['successo'] and cleanup_result['file_rimossi'] > 0:
                    logger.info(f"🧹 Pulizia automatica completata: {cleanup_result['file_rimossi']} file rimossi", "AUTO_CLEANUP")
            
        except Exception as e:
            logger.error(f"❌ Errore nel controllo backup automatico: {str(e)}", "BACKUP_AUTO", e)

    def _center_window(self):
        """Centra la finestra sullo schermo"""
        manager = getattr(self, "window_manager", None)
        if manager is not None and hasattr(manager, "center_current_windowed"):
            manager.center_current_windowed()
            return

        # Fallback difensivo.
        width = max(1024, int(self.root.winfo_width() or 1024))
        height = max(768, int(self.root.winfo_height() or 768))
        center_window(self.root, width, height)

    def _create_interface(self):
        """Crea l'interfaccia principale con sistema di tab - COMPLETAMENTE RESPONSIVE"""
        # Root -> Main container: espansione piena in entrambe le direzioni.
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        # Frame principale - COMPLETAMENTE RESPONSIVE
        self.main_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.main_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)  # type: ignore
        
        # Configura il ridimensionamento del frame principale
        self.main_frame.grid_rowconfigure(0, weight=0)  # Tab bar fissa
        self.main_frame.grid_rowconfigure(1, weight=1)  # Contenuto espandibile
        self.main_frame.grid_columnconfigure(0, weight=1)  # Larghezza completa

        # Frame per la barra delle tab
        self.tab_bar_frame = ctk.CTkFrame(
            self.main_frame, fg_color="transparent")
        self.tab_bar_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))  # type: ignore

        # Frame per il contenuto delle tab - COMPLETAMENTE RESPONSIVE
        self.tab_content_frame = ctk.CTkFrame(
            self.main_frame, fg_color="transparent")
        self.tab_content_frame.grid(row=1, column=0, sticky="nsew")  # type: ignore
        
        # Configura il ridimensionamento del contenuto delle tab
        self.tab_content_frame.grid_rowconfigure(0, weight=1)
        self.tab_content_frame.grid_columnconfigure(0, weight=1)

        # Inizializza i gestori
        self.tab_manager = TabManager(
            self.tab_bar_frame,
            self.tab_content_frame,
            self
        )
        self.screen_manager = ScreenManager(
            self.tab_content_frame,
            self
        )

        # Mostra la schermata appropriata in base al primo avvio
        if self.screen_manager:
            self.screen_manager.show_initial_screen()  # type: ignore

    def apri_gestione_clienti(self) -> None:
        """Apre la tab di gestione dei clienti."""
        try:
            # Pulisce il contenuto precedente se esiste
            self._clear_tab_content()
            
            if self.tab_manager and self.tab_manager.has_tab("clienti"):  # type: ignore
                self.tab_manager.switch_tab("clienti")  # type: ignore
            elif self.tab_manager:
                self.tab_manager.create_tab(  # type: ignore
                    "clienti", "👥 Gestione Clienti", self._clienti_tab_content)
        except Exception as e:
            print(f"Errore nell'aprire clienti: {e}")
            import traceback
            traceback.print_exc()

    def _clienti_tab_content(self) -> None:
        """Contenuto della tab gestione clienti"""
        # Pulisce il frame del contenuto
        if hasattr(self, 'tab_content_frame') and self.tab_content_frame is not None:
            for widget in self.tab_content_frame.winfo_children():  # type: ignore
                widget.destroy()  # type: ignore

            # Titolo
            title_label = ctk.CTkLabel(
                self.tab_content_frame,
                text="👥 Gestione Clienti",
                font=ctk.CTkFont(size=24, weight="bold")
            )
            title_label.pack(pady=20)  # type: ignore

        # Messaggio temporaneo
        info_label = ctk.CTkLabel(
            self.tab_content_frame,
            text="Funzionalità in sviluppo...\n\nQui sarà integrata la gestione clienti con la nuova architettura",
            font=ctk.CTkFont(size=16),
            text_color="#666666"
        )
        info_label.pack(pady=50)  # type: ignore

        # Pulsante per aprire la finestra completa (temporaneo)
        open_full_btn = ctk.CTkButton(
            self.tab_content_frame,
            text="🔧 Apri Gestione Clienti Completa",
            command=self._open_clienti_full,
            width=250,
            height=40,
            font=ctk.CTkFont(size=14)
        )
        open_full_btn.pack(pady=20)  # type: ignore

    def _open_clienti_full(self):
        """Apre la finestra completa di gestione clienti (temporaneo)"""
        try:
            # GUI clienti sarÃ  implementata con la nuova architettura modulare
            messagebox.showinfo(
                "Info", "GUI Clienti in sviluppo con nuova architettura modulare")
        except Exception as e:  # pylint: disable=broad-except
            error_msg = f"Errore imprevisto nell'aprire la gestione clienti:\n{str(e)}"
            messagebox.showerror("Errore", error_msg)

    def apri_impostazioni(self) -> None:
        """Apre la tab delle impostazioni."""
        try:
            # Pulisce il contenuto precedente se esiste
            self._clear_tab_content()
            
            if self.tab_manager and self.tab_manager.has_tab("impostazioni"):  # type: ignore
                self.tab_manager.switch_tab("impostazioni")  # type: ignore
            elif self.tab_manager:
                self.tab_manager.create_tab(  # type: ignore
                    "impostazioni", "⚙️ Impostazioni", self._impostazioni_tab_content)
        except Exception as e:
            print(f"Errore nell'aprire impostazioni: {e}")
            import traceback
            traceback.print_exc()

    def _clear_tab_content(self):
        """Pulisce il contenuto delle tab per evitare conflitti"""
        try:
            # Pulisce il frame principale del contenuto
            if hasattr(self, 'tab_content_frame') and self.tab_content_frame is not None:
                # Distruggi tutti i widget figli in modo sicuro
                widgets_to_destroy = list(self.tab_content_frame.winfo_children())  # type: ignore
                for widget in widgets_to_destroy:
                    try:
                        widget.destroy()  # type: ignore
                    except Exception:
                        pass
                
                # Forza l'aggiornamento della GUI
                self.tab_content_frame.update_idletasks()  # type: ignore
                
            # Pulisce anche eventuali riferimenti a GUI specifiche
            if hasattr(self, 'inventario_gui'):
                try:
                    del self.inventario_gui
                except Exception:
                    pass
                    
            # Pulisce il frame prodotti se esiste
            if hasattr(self, 'prodotti_frame') and self.prodotti_frame is not None:
                try:
                    for widget in self.prodotti_frame.winfo_children():  # type: ignore
                        widget.destroy()  # type: ignore
                except Exception:
                    pass
                    
        except Exception as e:
            print(f"Errore nella pulizia del contenuto: {e}")
            import traceback
            traceback.print_exc()

    def apri_inventario(self) -> None:
        """Apre la tab dell'inventario."""
        try:
            # Pulisce il contenuto precedente se esiste
            self._clear_tab_content()
            
            if self.tab_manager and self.tab_manager.has_tab("inventario"):  # type: ignore
                self.tab_manager.switch_tab("inventario")  # type: ignore
            elif self.tab_manager:
                self.tab_manager.create_tab(  # type: ignore
                    "inventario", "📦 Inventario", self._inventario_tab_content)
        except Exception as e:
            print(f"Errore nell'aprire inventario: {e}")
            import traceback
            traceback.print_exc()

    def apri_finanze(self, focus: Optional[str] = None) -> None:
        """Apre la tab finanze tramite modulo dedicato."""
        try:
            from src.modules.finanze.routes import open_finance
            open_finance(self, focus=focus)
        except Exception as e:
            print(f"Errore nell'aprire finanze: {e}")
            import traceback
            traceback.print_exc()

    def _finanze_tab_content(self) -> None:
        """Compatibilità legacy: inoltra al nuovo modulo finanze."""
        try:
            from src.modules.finanze.routes import open_finance_home
            open_finance_home(self, focus=self._finanze_focus)
            self._finanze_focus = None
        except Exception as e:
            messagebox.showerror("Errore", f"Errore apertura Finanze: {e}")

    def _impostazioni_tab_content(self) -> None:
        """Contenuto della tab impostazioni"""
        if not self.tab_content_frame or not self.app_controller or not self.icon_manager:
            return
        # Crea l'istanza della GUI delle impostazioni
        from src.gui.impostazioni_gui import ImpostazioniGUI
        self.impostazioni_gui = ImpostazioniGUI(
            self.tab_content_frame,
            self.app_controller,
            self.icon_manager,
            self.root,
            self.officina_controller,
            self  # Passa l'oggetto app
        )
        
        # Crea il contenuto delle impostazioni
        if self.impostazioni_gui:
            self.impostazioni_gui.create_impostazioni_content()  # type: ignore

    def _open_impostazioni_full(self):
        """Apre la finestra completa delle impostazioni (temporaneo)"""
        try:
            # GUI impostazioni sarÃ  implementata con la nuova architettura modulare
            messagebox.showinfo(
                "Info", "GUI Impostazioni in sviluppo con nuova architettura modulare")
        except Exception as e:  # pylint: disable=broad-except
            error_msg = f"Errore imprevisto nell'aprire le impostazioni:\n{str(e)}"
            messagebox.showerror("Errore", error_msg)

    def _nuovo(self) -> None:
        """Crea un nuovo lavoro (riparazioni o biciclette)"""
        if self.tab_manager and self.tab_manager.has_tab("nuovo_lavoro"):  # type: ignore
            self.tab_manager.switch_tab("nuovo_lavoro")  # type: ignore
        elif self.tab_manager:
            self.tab_manager.create_tab(  # type: ignore
                "nuovo_lavoro", "🆕 Nuovo Lavoro", self._nuovo_lavoro_tab_content)
    
    def _nuovo_lavoro_tab_content(self) -> None:
        """Contenuto della tab nuovo lavoro"""
        if self.nuovo_lavoro_controller:
            self.nuovo_lavoro_controller.mostra_nuovo_lavoro_content()  # type: ignore
    
    def _clienti(self) -> None:
        """Apre il database clienti"""
        if self.tab_manager and self.tab_manager.has_tab("clienti"):  # type: ignore
            self.tab_manager.switch_tab("clienti")  # type: ignore
        elif self.tab_manager:
            self.tab_manager.create_tab(  # type: ignore
                "clienti", "👥 Database Clienti", self._clienti_tab_content)
    
    # removed duplicated __init__ that overwrote the real constructor

    def apri_genera_ordini(self) -> None:
        """Apre la tab per generazione ordini ricambi."""
        if self.tab_manager and self.tab_manager.has_tab("genera_ordini"):  # type: ignore
            self.tab_manager.switch_tab("genera_ordini")  # type: ignore
        elif self.tab_manager:
            self.tab_manager.create_tab(  # type: ignore
                "genera_ordini", "🤖 Genera Ordini", self._genera_ordini_tab_content
            )

    def apri_ordini_in_corso(self) -> None:
        """Apre la stessa vista ordini, focalizzata sugli ordini correnti."""
        self.apri_genera_ordini()

    def _genera_ordini_tab_content(self) -> None:
        """Contenuto tab ordini ricambi."""
        if not self.tab_content_frame:
            return

        for widget in self.tab_content_frame.winfo_children():
            widget.destroy()

        if not hasattr(self, "ordini_gui") or self.ordini_gui is None:
            from src.gui.ordini_gui import OrdiniGUI
            self.ordini_gui = OrdiniGUI(self)

        if self.ordini_gui is not None:
            self.ordini_gui.mostra_genera_ordini_content(self.tab_content_frame)
        else:
            messagebox.showerror("Errore", "Impossibile inizializzare la GUI ordini.")
    
    def _vendite_tab_content(self) -> None:
        """Contenuto della tab vendite"""
        if self.vendite_controller:
            self.vendite_controller.mostra_vendite_content()  # type: ignore
 
    # ===== GESTIONE INTERVENTI E RICAMBI =====

    def _on_stato_valutazione_change(self, choice: str, fields_frame: Any, dialog: Any) -> None:
        """Gestisce il cambio di stato valutazione"""

        # ...existing code...
        try:
            if choice == "Da riparare":
                if hasattr(self, '_mostra_selezione_interventi'):
                    self._mostra_selezione_interventi(fields_frame, dialog)  # type: ignore
            else:
                if hasattr(self, '_nascondi_selezione_interventi'):
                    self._nascondi_selezione_interventi(fields_frame)  # type: ignore
        except Exception as e:
            logger.error(f"Errore cambio stato valutazione: {str(e)}")

    def _on_necessita_riparazioni_change(self, checked: bool, fields_frame: Any, dialog: Any) -> None:
        """Gestisce il cambio di necessita riparazioni"""
        try:
            if checked:
                # Mostra selezione operazioni e ricambi nella stessa finestra
                if hasattr(self, '_mostra_selezione_interventi'):
                    self._mostra_selezione_interventi(fields_frame, dialog)  # type: ignore
            else:
                if hasattr(self, '_nascondi_selezione_interventi'):
                    self._nascondi_selezione_interventi(fields_frame)  # type: ignore
        except Exception as e:
            logger.error(f"Errore cambio necessita riparazioni: {str(e)}")


    def _mostra_lista_bici_ricondizionate_con_costi(self, biciclette: List[Dict[str, Any]], titolo: str, sottotitolo: str) -> None:
        """Mostra una lista di biciclette ricondizionate con gestione costi"""
        try:
            # Pulisce il frame del contenuto
            if self.tab_content_frame:
                for widget in self.tab_content_frame.winfo_children():  # type: ignore
                    widget.destroy()  # type: ignore

            # Titolo
            title_label = ctk.CTkLabel(
                self.tab_content_frame,
                text=titolo,
                font=ctk.CTkFont(size=24, weight="bold")
            )
            title_label.pack(pady=20)  # type: ignore

            # Sottotitolo
            subtitle_label = ctk.CTkLabel(
                self.tab_content_frame,
                text=sottotitolo,
                font=ctk.CTkFont(size=16)
            )
            subtitle_label.pack(pady=(0, 30))  # type: ignore

            if not biciclette:
                # Nessuna bicicletta
                no_bici_label = ctk.CTkLabel(
                    self.tab_content_frame,
                    text="Nessuna bicicletta trovata",
                    font=ctk.CTkFont(size=16),
                    text_color="#6B7280"
                )
                no_bici_label.pack(pady=50)  # type: ignore
            else:
                # Frame scrollabile per la lista
                scroll_frame = ctk.CTkScrollableFrame(self.tab_content_frame, height=400)
                scroll_frame.pack(fill="both", expand=True, padx=20, pady=20)  # type: ignore

                # Mostra ogni bicicletta con gestione costi
                for bici in biciclette:
                    self._create_bici_ricondizionata_widget_con_costi(scroll_frame, bici)

            # Pulsanti di controllo
            button_frame = ctk.CTkFrame(self.tab_content_frame, fg_color="transparent")
            button_frame.pack(pady=20)  # type: ignore

            # Pulsante Torna indietro
            back_btn = ctk.CTkButton(
                button_frame,
                text="⬅️ Torna Indietro",
                command=self._seleziona_bici_ricondizionate if hasattr(self, '_seleziona_bici_ricondizionate') else lambda: None,  # type: ignore
                width=200,
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#6B7280",
                hover_color="#4B5563"
            )
            back_btn.pack(side="left", padx=10)  # type: ignore

            # Pulsante Chiudi tab
            close_btn = ctk.CTkButton(
                button_frame,
                text="❌ Chiudi Tab",
                command=lambda: self.tab_manager.close_tab("nuovo_lavoro") if self.tab_manager else None,  # type: ignore
                width=200,
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#DC2626",
                hover_color="#B91C1C"
            )
            close_btn.pack(side="left", padx=10)  # type: ignore

        except Exception as e:
            logger.error(f"Errore mostrazione lista bici ricondizionate con costi: {e}")
            messagebox.showerror("Errore", f"Errore nella visualizzazione: {e}")

    def _create_bici_ricondizionata_widget_con_costi(self, parent: Any, bici: Dict[str, Any]) -> None:
        """Crea un widget per una bicicletta ricondizionata con gestione costi"""
        try:
            # Frame per la bicicletta
            bici_frame = ctk.CTkFrame(parent)
            bici_frame.pack(fill="x", padx=10, pady=10)  # type: ignore

            # Informazioni principali
            info_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            info_frame.pack(fill="x", padx=15, pady=10)  # type: ignore

            # Marca e modello
            marca_modello = ctk.CTkLabel(
                info_frame,
                text=f"{bici['marca']} {bici['modello']}",
                font=ctk.CTkFont(size=16, weight="bold")
            )
            marca_modello.pack(anchor="w")  # type: ignore

            # Codice e stato
            codice_stato = ctk.CTkLabel(
                info_frame,
                text=f"Codice: {bici['codice']} | Stato: {bici.get('stato_ricondizionamento', 'N/A')}",  # type: ignore
                font=ctk.CTkFont(size=12)
            )
            codice_stato.pack(anchor="w")  # type: ignore

            # Dettagli
            dettagli = []
            if bici.get('anno'):  # type: ignore
                dettagli.append(f"Anno: {bici['anno']}")  # type: ignore
            if bici.get('colore'):  # type: ignore
                dettagli.append(f"Colore: {bici['colore']}")  # type: ignore
            if bici.get('taglia'):  # type: ignore
                dettagli.append(f"Taglia: {bici['taglia']}")  # type: ignore
            
            if dettagli:
                dettagli_label = ctk.CTkLabel(
                    info_frame,
                    text=" | ".join(str(d) for d in dettagli),  # type: ignore
                    font=ctk.CTkFont(size=11),
                    text_color="#6B7280"
                )
                dettagli_label.pack(anchor="w")  # type: ignore

            # Costi attuali
            costi_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            costi_frame.pack(fill="x", padx=15, pady=(0, 10))  # type: ignore

            costo_acquisto = bici.get('prezzo_acquisto', 0)  # type: ignore
            costo_totale = bici.get('costo_totale', 0)  # type: ignore

            ctk.CTkLabel(
                costi_frame,
                text=f"Acquisto: €{costo_acquisto:.2f} | Costo Totale: €{costo_totale:.2f}",
                font=ctk.CTkFont(size=11, weight="bold")
            ).pack(anchor="w")  # type: ignore

            # Pulsanti azione
            actions_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            actions_frame.pack(fill="x", padx=15, pady=(0, 10))  # type: ignore

            # Pulsante Modifica Scheda Lavoro
            modifica_scheda_btn = ctk.CTkButton(
                actions_frame,
                text="🔧 Modifica Scheda",
                command=lambda: self._modifica_scheda_lavoro_ricondizionata(bici),
                width=120,
                height=30,
                font=ctk.CTkFont(size=11),
                fg_color="#7C3AED",
                hover_color="#6D28D9"
            )
            modifica_scheda_btn.pack(side="left", padx=5)  # type: ignore

            # Pulsante Calcola Costi
            calcola_btn = ctk.CTkButton(
                actions_frame,
                text="💰 Calcola Costi",
                command=lambda: self._calcola_costi_ricondizionamento(bici),
                width=120,
                height=30,
                font=ctk.CTkFont(size=11),
                fg_color="#10B981",
                hover_color="#059669"
            )
            calcola_btn.pack(side="left", padx=5)  # type: ignore

            # Pulsante Modifica Costo
            modifica_costo_btn = ctk.CTkButton(
                actions_frame,
                text="✏️ Modifica Costo",
                command=lambda: self._modifica_costo_bicicletta(bici),
                width=120,
                height=30,
                font=ctk.CTkFont(size=11),
                fg_color="#3B82F6",
                hover_color="#2563EB"
            )
            modifica_costo_btn.pack(side="left", padx=5)  # type: ignore

            # Pulsante Dettagli
            dettagli_btn = ctk.CTkButton(
                actions_frame,
                text="📋 Dettagli",
                command=lambda: self._mostra_dettagli_bici_ricondizionata(bici),
                width=100,
                height=30,
                font=ctk.CTkFont(size=11)
            )
            dettagli_btn.pack(side="left", padx=5)  # type: ignore

            # Pulsante Elimina
            elimina_btn = ctk.CTkButton(
                actions_frame,
                text="🗑️ Elimina",
                command=lambda: self._elimina_bici_ricondizionata(bici),
                width=100,
                height=30,
                font=ctk.CTkFont(size=11),
                fg_color="#DC2626",
                hover_color="#B91C1C"
            )
            elimina_btn.pack(side="left", padx=5)  # type: ignore

        except Exception as e:
            logger.error(f"Errore creazione widget bici ricondizionata con costi: {e}")

    def _modifica_scheda_lavoro_ricondizionata(self, bici: Dict[str, Any]) -> None:
        """Modifica la scheda di lavoro per una bicicletta ricondizionata"""
        try:
            # Crea finestra modifica scheda lavoro
            dialog = ctk.CTkToplevel(self.root)
            dialog.title(f"Modifica Scheda Lavoro - {bici['marca']} {bici['modello']}")
            dialog.geometry("1000x700")
            dialog.transient(self.root)
            dialog.grab_set()
            
            # Centra la finestra
            x = (dialog.winfo_screenwidth() // 2) - (1000 // 2)
            y = (dialog.winfo_screenheight() // 2) - (700 // 2)
            dialog.geometry(f"1000x700+{x}+{y}")
            
            # Titolo
            title_label = ctk.CTkLabel(
                dialog,
                text=f"🔧 Modifica Scheda Lavoro - {bici['marca']} {bici['modello']}",
                font=ctk.CTkFont(size=18, weight="bold")
            )
            title_label.pack(pady=15)  # type: ignore
            
            # Sottotitolo
            subtitle_label = ctk.CTkLabel(
                dialog,
                text="Modifica operazioni e ricambi, poi ricalcola i costi automaticamente",
                font=ctk.CTkFont(size=12),
                text_color="gray"
            )
            subtitle_label.pack(pady=(0, 20))  # type: ignore
            
            # Tabview per le sezioni
            tabview = ctk.CTkTabview(dialog, width=950, height=500)
            tabview.pack(padx=20, pady=10)  # type: ignore
            
            # Tab 1: Operazioni
            tab_operazioni = tabview.add("🔧 Operazioni")
            self._create_modifica_operazioni_tab(tab_operazioni, bici, dialog)
            
            # Tab 2: Ricambi
            tab_ricambi = tabview.add("⚙️ Ricambi")
            self._create_modifica_ricambi_tab(tab_ricambi, bici, dialog)
            
            # Tab 3: Calcolo Prezzo
            tab_prezzo = tabview.add("💰 Calcolo Prezzo")
            self._create_calcolo_prezzo_ricondizionata_tab(tab_prezzo, bici, dialog)
            
            # Pulsanti di controllo
            control_frame = ctk.CTkFrame(dialog, fg_color="transparent")
            control_frame.pack(pady=20)  # type: ignore
            
            # Pulsante Salva Modifiche
            salva_btn = ctk.CTkButton(
                control_frame,
                text="💾 Salva Modifiche e Ricalcola",
                command=lambda: self._salva_modifiche_scheda_lavoro(bici, dialog),
                width=200,
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#059669",
                hover_color="#047857"
            )
            salva_btn.pack(side="left", padx=10)  # type: ignore
            
            # Pulsante Annulla
            annulla_btn = ctk.CTkButton(
                control_frame,
                text="❌ Annulla",
                command=dialog.destroy,
                width=150,
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#6B7280",
                hover_color="#4B5563"
            )
            annulla_btn.pack(side="left", padx=10)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore modifica scheda lavoro ricondizionata: {e}")
            messagebox.showerror("Errore", f"Errore nella modifica scheda: {e}")

    def _create_modifica_operazioni_tab(self, tab: Any, bici: Dict[str, Any], dialog: Any) -> None:
        """Crea la tab per modificare le operazioni"""
        try:
            # Titolo
            ctk.CTkLabel(
                tab,
                text="🔧 Modifica Operazioni Eseguite:",
                font=ctk.CTkFont(size=16, weight="bold")
            ).pack(pady=10)  # type: ignore
            
            # Sottotitolo
            ctk.CTkLabel(
                tab,
                text="Seleziona le operazioni che sono state effettivamente eseguite",
                font=ctk.CTkFont(size=12),
                text_color="gray"
            ).pack(pady=(0, 15))  # type: ignore
            
            # Frame scrollabile per le operazioni
            scroll_frame = ctk.CTkScrollableFrame(tab, height=300)
            scroll_frame.pack(fill="both", expand=True, padx=20, pady=10)  # type: ignore
            
            # Inizializza controller se non esiste
            if not hasattr(self, 'bici_usate_controller'):
                from src.modules.biciclette.bici_usate_controller import BiciUsateController
                self.bici_usate_controller = BiciUsateController("data", self.app_controller)
            
            # Ottieni operazioni disponibili
            operazioni_disponibili = self.bici_usate_controller.get_interventi_disponibili()
            
            # Variabili per i checkbox
            self.operazioni_modifica_vars: Dict[str, Any] = {}
            
            # Crea checkbox per ogni operazione
            for operazione in operazioni_disponibili:
                var = ctk.BooleanVar()
                self.operazioni_modifica_vars[operazione['id']] = var
                
                check = ctk.CTkCheckBox(
                    scroll_frame,
                    text=operazione['nome'],
                    variable=var
                )
                check.pack(anchor="w", pady=2)  # type: ignore
            
            # Pulsante Continua a Ricambi
            continua_ricambi_btn = ctk.CTkButton(
                tab,
                text="⚙️ Continua a Ricambi",
                command=lambda: self.tab_manager.set_tab("⚙️ Ricambi") if self.tab_manager and hasattr(self.tab_manager, 'set_tab') else None,  # type: ignore
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#7C3AED",
                hover_color="#6D28D9"
            )
            continua_ricambi_btn.pack(pady=15)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore creazione tab modifica operazioni: {e}")

    def _create_modifica_ricambi_tab(self, tab: Any, bici: Dict[str, Any], dialog: Any) -> None:
        """Crea la tab per modificare i ricambi"""
        try:
            # Titolo
            ctk.CTkLabel(
                tab,
                text="⚙️ Modifica Ricambi Utilizzati:",
                font=ctk.CTkFont(size=16, weight="bold")
            ).pack(pady=10)  # type: ignore
            
            # Sottotitolo
            ctk.CTkLabel(
                tab,
                text="Seleziona i ricambi che sono stati effettivamente utilizzati",
                font=ctk.CTkFont(size=12),
                text_color="gray"
            ).pack(pady=(0, 15))  # type: ignore
            
            # Frame scrollabile per i ricambi
            scroll_frame = ctk.CTkScrollableFrame(tab, height=300)
            scroll_frame.pack(fill="both", expand=True, padx=20, pady=10)  # type: ignore
            
            # Ottieni ricambi disponibili
            ricambi_disponibili = self.bici_usate_controller.get_ricambi_disponibili()
            
            # Variabili per i checkbox
            self.ricambi_modifica_vars: Dict[int, ctk.BooleanVar] = {}
            
            # Crea checkbox per ogni ricambio
            for ricambio in ricambi_disponibili:
                var = ctk.BooleanVar()
                self.ricambi_modifica_vars[ricambio['id']] = var
                
                check = ctk.CTkCheckBox(
                    scroll_frame,
                    text=ricambio['nome'],
                    variable=var
                )
                check.pack(anchor="w", pady=2)  # type: ignore
            
            # Pulsante Continua a Calcolo Prezzo
            continua_prezzo_btn = ctk.CTkButton(
                tab,
                text="💰 Continua a Calcolo Prezzo",
                command=lambda: self._continua_a_calcolo_prezzo_ricondizionata(dialog),
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#7C3AED",
                hover_color="#6D28D9"
            )
            continua_prezzo_btn.pack(pady=15)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore creazione tab modifica ricambi: {e}")

    def _continua_a_calcolo_prezzo_ricondizionata(self, dialog: Any) -> None:
        """Passa al calcolo prezzo per bici ricondizionata"""
        try:
            # Trova il tabview nella finestra
            for widget in dialog.winfo_children():
                if isinstance(widget, ctk.CTkTabview):
                    widget.set("💰 Calcolo Prezzo")
                    break
        except Exception as e:
            logger.error(f"Errore continua a calcolo prezzo ricondizionata: {e}")

    def _create_calcolo_prezzo_ricondizionata_tab(self, tab: Any, bici: Dict[str, Any], dialog: Any) -> None:
        """Crea la tab per il calcolo prezzo delle bici ricondizionate"""
        try:
            # Titolo
            ctk.CTkLabel(
                tab,
                text="💰 Calcolo Prezzo di Vendita:",
                font=ctk.CTkFont(size=16, weight="bold")
            ).pack(pady=10)  # type: ignore
            
            # Sottotitolo
            ctk.CTkLabel(
                tab,
                text="Calcolo automatico basato su costi + moltiplicatore 2x",
                font=ctk.CTkFont(size=12),
                text_color="gray"
            ).pack(pady=(0, 20))  # type: ignore
            
            # Frame per i controlli
            controls_frame = ctk.CTkFrame(tab)
            controls_frame.pack(fill="x", padx=20, pady=10)  # type: ignore
            
            # Checkbox IVA
            self.iva_modifica_var = ctk.BooleanVar(value=False)
            iva_check = ctk.CTkCheckBox(
                controls_frame,
                text="Includi IVA (22%)",
                variable=self.iva_modifica_var,
                command=lambda: self._on_iva_change_modifica(self.iva_modifica_var.get(), tab, bici)  # type: ignore
            )
            iva_check.pack(pady=10)  # type: ignore
            
            # Pulsante Ricalcola
            ricalcola_btn = ctk.CTkButton(
                controls_frame,
                text="🔄 Ricalcola Prezzo",
                command=lambda: self._ricalcola_prezzo_ricondizionata(tab, bici),
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#10B981",
                hover_color="#059669"
            )
            ricalcola_btn.pack(pady=15)  # type: ignore
            
            # Frame per i risultati
            self.risultati_prezzo_frame = ctk.CTkFrame(tab)
            self.risultati_prezzo_frame.pack(fill="both", expand=True, padx=20, pady=10)  # type: ignore
            
            # Calcola automaticamente all'apertura
            self._ricalcola_prezzo_ricondizionata(tab, bici)
            
        except Exception as e:
            logger.error(f"Errore creazione tab calcolo prezzo ricondizionata: {e}")

    def _on_iva_change_modifica(self, con_iva: bool, tab: Any, bici: Dict[str, Any]) -> None:
        """Gestisce il cambio IVA nella modifica"""
        try:
            self._ricalcola_prezzo_ricondizionata(tab, bici)
        except Exception as e:
            logger.error(f"Errore cambio IVA modifica: {e}")

    def _ricalcola_prezzo_ricondizionata(self, tab: Any, bici: Dict[str, Any]) -> None:
        """Ricalcola il prezzo per bici ricondizionata"""
        try:
            # Pulisci i risultati precedenti
            if self.risultati_prezzo_frame:
                for widget in self.risultati_prezzo_frame.winfo_children():  # type: ignore
                    widget.destroy()  # type: ignore
            
            # Ottieni costo acquisto
            costo_acquisto = bici.get('prezzo_acquisto', 0.0)  # type: ignore
            
            # Calcola costo ricambi selezionati
            costo_ricambi = 0.0
            if hasattr(self, 'ricambi_modifica_vars'):
                ricambi_disponibili = self.bici_usate_controller.get_ricambi_disponibili()
                for ricambio_id, var in self.ricambi_modifica_vars.items():  # type: ignore
                    if var.get():  # type: ignore
                        for ricambio in ricambi_disponibili:
                            if ricambio['id'] == ricambio_id:
                                costo_ricambi += ricambio['prezzo_vendita']
                                break
            
            # Calcola il prezzo
            calcolo = self.pricing_controller.calcola_prezzo_bicicletta(
                costo_acquisto=costo_acquisto,
                costo_ricambi=costo_ricambi,
                con_iva=self.iva_modifica_var.get()  # type: ignore
            )
            
            # Mostra i dettagli del calcolo
            self._mostra_dettagli_calcolo_modifica(self.risultati_prezzo_frame, calcolo)
            
        except Exception as e:
            logger.error(f"Errore ricalcolo prezzo ricondizionata: {e}")

    def _mostra_dettagli_calcolo_modifica(self, parent: Any, calcolo: Dict[str, Any]) -> None:
        """Mostra i dettagli del calcolo nella modifica"""
        try:
            # Frame per i dettagli
            dettagli_frame = ctk.CTkScrollableFrame(parent, height=200)
            dettagli_frame.pack(fill="both", expand=True, padx=10, pady=10)  # type: ignore
            
            # Costi base
            ctk.CTkLabel(
                dettagli_frame,
                text="📊 Costi Base:",
                font=ctk.CTkFont(size=14, weight="bold")
            ).pack(pady=(10, 5), anchor="w")  # type: ignore
            
            ctk.CTkLabel(
                dettagli_frame,
                text=f"  • Costo acquisto: €{calcolo['costo_acquisto']:.2f}",
                font=ctk.CTkFont(size=12)
            ).pack(anchor="w", pady=2)  # type: ignore
            
            ctk.CTkLabel(
                dettagli_frame,
                text=f"  • Costo ricambi: €{calcolo['costo_ricambi']:.2f}",
                font=ctk.CTkFont(size=12)
            ).pack(anchor="w", pady=2)  # type: ignore
            
            ctk.CTkLabel(
                dettagli_frame,
                text=f"  • Costo totale: €{calcolo['costo_totale']:.2f}",
                font=ctk.CTkFont(size=12, weight="bold")
            ).pack(anchor="w", pady=(5, 10))  # type: ignore
            
            # Calcolo prezzo
            ctk.CTkLabel(
                dettagli_frame,
                text="🧮 Calcolo Prezzo:",
                font=ctk.CTkFont(size=14, weight="bold")
            ).pack(pady=(10, 5), anchor="w")  # type: ignore
            
            ctk.CTkLabel(
                dettagli_frame,
                text=f"  • Formula: (Costo totale) × {calcolo['moltiplicatore']:.1f}",
                font=ctk.CTkFont(size=12)
            ).pack(anchor="w", pady=2)  # type: ignore
            
            ctk.CTkLabel(
                dettagli_frame,
                text=f"  • Calcolo: €{calcolo['costo_totale']:.2f} × {calcolo['moltiplicatore']:.1f} = €{calcolo['prezzo_base']:.2f}",
                font=ctk.CTkFont(size=12)
            ).pack(anchor="w", pady=2)  # type: ignore
            
            if calcolo['con_iva']:
                ctk.CTkLabel(
                    dettagli_frame,
                    text=f"  • IVA ({calcolo['iva_percentuale']:.1f}%): €{calcolo['iva_applicata']:.2f}",
                    font=ctk.CTkFont(size=12)
                ).pack(anchor="w", pady=2)  # type: ignore
            
            ctk.CTkLabel(
                dettagli_frame,
                text=f"  • Arrotondamento: €{calcolo['prezzo_base']:.2f} → €{calcolo['prezzo_finale']:.2f}",
                font=ctk.CTkFont(size=12)
            ).pack(anchor="w", pady=2)  # type: ignore
            
            # Risultato finale
            ctk.CTkLabel(
                dettagli_frame,
                text="💰 Prezzo di Vendita Suggerito:",
                font=ctk.CTkFont(size=16, weight="bold"),
                text_color="#059669"
            ).pack(pady=(20, 5), anchor="w")  # type: ignore
            
            ctk.CTkLabel(
                dettagli_frame,
                text=f"€{calcolo['prezzo_finale']:.2f}",
                font=ctk.CTkFont(size=24, weight="bold"),
                text_color="#059669"
            ).pack(anchor="w", pady=5)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore mostrazione dettagli calcolo modifica: {e}")

    def _salva_modifiche_scheda_lavoro(self, bici: Dict[str, Any], dialog: Any) -> None:
        """Salva le modifiche alla scheda lavoro e ricalcola i costi"""
        try:
            # Raccogli operazioni selezionate
            operazioni_selezionate = []
            if hasattr(self, 'operazioni_modifica_vars'):
                for operazione_id, var in self.operazioni_modifica_vars.items():  # type: ignore
                    if var.get():  # type: ignore
                        operazioni_selezionate.append(operazione_id)  # type: ignore
            
            # Raccogli ricambi selezionati
            ricambi_selezionati = []
            if hasattr(self, 'ricambi_modifica_vars'):
                for ricambio_id, var in self.ricambi_modifica_vars.items():  # type: ignore
                    if var.get():  # type: ignore
                        ricambi_selezionati.append(ricambio_id)  # type: ignore
            
            # Calcola il nuovo prezzo
            costo_acquisto = bici.get('prezzo_acquisto', 0.0)  # type: ignore
            costo_ricambi = 0.0
            
            if hasattr(self, 'ricambi_modifica_vars'):
                ricambi_disponibili = self.bici_usate_controller.get_ricambi_disponibili()
                for ricambio_id, var in self.ricambi_modifica_vars.items():  # type: ignore
                    if var.get():  # type: ignore
                        for ricambio in ricambi_disponibili:
                            if ricambio['id'] == ricambio_id:
                                costo_ricambi += ricambio['prezzo_vendita']
                                break
            
            # Calcola prezzo finale
            calcolo = self.pricing_controller.calcola_prezzo_bicicletta(
                costo_acquisto=costo_acquisto,
                costo_ricambi=costo_ricambi,
                con_iva=self.iva_modifica_var.get()  # type: ignore
            )
            
            # Salva il calcolo nel database
            self.pricing_controller.salva_calcolo_bicicletta(
                bicicletta_id=bici['id'],
                tipo_bicicletta="ricondizionata",
                calcolo=calcolo
            )
            
            # Mostra conferma
            messagebox.showinfo(
                "Modifiche Salvate",
                f"Scheda lavoro aggiornata per {bici['marca']} {bici['modello']}!\n\n"
                f"Operazioni eseguite: {len(operazioni_selezionate or [])}\n"  # type: ignore
                f"Ricambi utilizzati: {len(ricambi_selezionati or [])}\n"  # type: ignore
                f"Prezzo di vendita: €{calcolo['prezzo_finale']:.2f}\n\n"
                "I costi sono stati ricalcolati automaticamente."
            )
            
            # Chiudi la finestra
            dialog.destroy()
            
            # Aggiorna la lista
            self._mostra_bici_in_lavorazione()
            
        except Exception as e:
            logger.error(f"Errore salvataggio modifiche scheda lavoro: {e}")
            messagebox.showerror("Errore", f"Errore nel salvataggio: {e}")

    def _calcola_costi_ricondizionamento(self, bici: Dict[str, Any]) -> None:
        """Calcola i costi di ricondizionamento per una bicicletta"""
        try:
            # Crea finestra calcolo costi
            dialog = ctk.CTkToplevel(self.root)
            dialog.title("Calcolo Costi Ricondizionamento")
            dialog.geometry("800x600")
            dialog.transient(self.root)
            dialog.grab_set()
            
            # Centra la finestra
            x = (dialog.winfo_screenwidth() // 2) - (800 // 2)
            y = (dialog.winfo_screenheight() // 2) - (600 // 2)
            dialog.geometry(f"800x600+{x}+{y}")
            
            # Titolo
            title_label = ctk.CTkLabel(
                dialog,
                text=f"💰 Calcolo Costi - {bici['marca']} {bici['modello']}",
                font=ctk.CTkFont(size=18, weight="bold")
            )
            title_label.pack(pady=15)  # type: ignore
            
            # Frame per i controlli
            controls_frame = ctk.CTkFrame(dialog)
            controls_frame.pack(fill="x", padx=20, pady=10)  # type: ignore
            
            # Checkbox IVA
            iva_var = ctk.BooleanVar(value=True)
            iva_check = ctk.CTkCheckBox(
                controls_frame,
                text="Includi IVA (22%)",
                variable=iva_var,
                command=lambda: self._on_iva_change(iva_var.get(), dialog, bici)  # type: ignore
            )
            iva_check.pack(side="left", padx=10, pady=10)  # type: ignore
            
            # Pulsante Ricalcola
            ricalcola_btn = ctk.CTkButton(
                controls_frame,
                text="🔄 Ricalcola",
                command=lambda: self._ricalcola_costi(dialog, bici, iva_var.get()),  # type: ignore
                width=120,
                height=30
            )
            ricalcola_btn.pack(side="right", padx=10, pady=10)  # type: ignore
            
            # Frame per i risultati
            results_frame = ctk.CTkScrollableFrame(dialog, height=400)
            results_frame.pack(fill="both", expand=True, padx=20, pady=10)  # type: ignore
            
            # Calcola costi iniziali
            self._ricalcola_costi(dialog, bici, iva_var.get())  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore calcolo costi ricondizionamento: {e}")
            messagebox.showerror("Errore", f"Errore nel calcolo: {e}")

    def _on_iva_change(self, con_iva: bool, dialog: Any, bici: Dict[str, Any]) -> None:
        """Gestisce il cambio di IVA"""
        self._ricalcola_costi(dialog, bici, con_iva)

    def _ricalcola_costi(self, dialog: Any, bici: Dict[str, Any], con_iva: bool) -> None:
        """Ricalcola i costi di ricondizionamento"""
        try:
            # Trova il frame dei risultati
            results_frame = None
            for widget in dialog.winfo_children():
                if isinstance(widget, ctk.CTkScrollableFrame):
                    results_frame = widget
                    break
            
            if not results_frame:
                return
            
            # Pulisci il frame
            for widget in results_frame.winfo_children():
                widget.destroy()
            
            # Ottieni ricambi disponibili
            ricambi_disponibili = self.bici_ricondizionate_controller.get_ricambi_disponibili()
            
            if not ricambi_disponibili:
                ctk.CTkLabel(
                    results_frame,
                    text="Nessun ricambio disponibile",
                    font=ctk.CTkFont(size=14),
                    text_color="#6B7280"
                ).pack(pady=20)  # type: ignore
                return
            
            # Crea sezione selezione ricambi
            ctk.CTkLabel(
                results_frame,
                text="🔧 Seleziona Ricambi Necessari:",
                font=ctk.CTkFont(size=14, weight="bold")
            ).pack(pady=10, anchor="w")  # type: ignore
            
            # Variabili per checkbox
            ricambi_vars: Dict[str, Any] = {}
            quantita_vars: Dict[str, Any] = {}
            
            # Raggruppa ricambi per categoria
            ricambi_per_categoria = {}
            for ricambio in ricambi_disponibili:
                categoria = ricambio['categoria']
                if categoria not in ricambi_per_categoria:
                    ricambi_per_categoria[categoria] = []
                ricambi_per_categoria[categoria].append(ricambio)  # type: ignore
            
            # Crea checkbox per ogni categoria
            for categoria, ricambi_cat in ricambi_per_categoria.items():  # type: ignore
                # Titolo categoria
                ctk.CTkLabel(
                    results_frame,
                    text=f"{categoria}:",
                    font=ctk.CTkFont(size=12, weight="bold")
                ).pack(pady=(10, 5), anchor="w")  # type: ignore
                
                # Frame per ricambi della categoria
                cat_frame = ctk.CTkFrame(results_frame, fg_color="transparent")
                cat_frame.pack(fill="x", padx=20, pady=5)  # type: ignore
                
                for ricambio in ricambi_cat:  # type: ignore
                    # Frame per singolo ricambio
                    ricambio_frame = ctk.CTkFrame(cat_frame)
                    ricambio_frame.pack(fill="x", padx=5, pady=2)  # type: ignore
                    
                    # Checkbox selezione
                    var = ctk.BooleanVar()
                    ricambi_vars[ricambio['id']] = var
                    
                    checkbox = ctk.CTkCheckBox(
                        ricambio_frame,
                        text=f"{ricambio['nome']} - €{ricambio['prezzo_acquisto']:.2f} (Disponibili: {ricambio['quantita_disponibile']})",
                        variable=var,
                        command=lambda: self._on_ricambi_change(results_frame, bici, con_iva, ricambi_vars, quantita_vars)  # type: ignore
                    )
                    checkbox.pack(side="left", padx=10, pady=5)  # type: ignore
                    
                    # Entry quantitÃ 
                    quantita_var = ctk.StringVar(value="1")
                    quantita_vars[ricambio['id']] = quantita_var
                    
                    quantita_entry = ctk.CTkEntry(
                        ricambio_frame,
                        textvariable=quantita_var,
                        width=50,
                        placeholder_text="Qty"
                    )
                    quantita_entry.pack(side="right", padx=10, pady=5)  # type: ignore
                    
                    quantita_entry.bind('<KeyRelease>', lambda e: self._on_ricambi_change(results_frame, bici, con_iva, ricambi_vars, quantita_vars))  # type: ignore
            
            # Calcola costi iniziali
            self._on_ricambi_change(results_frame, bici, con_iva, ricambi_vars, quantita_vars)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore ricalcolo costi: {e}")

    def _on_ricambi_change(self, results_frame: Any, bici: Dict[str, Any], con_iva: bool, ricambi_vars: Dict[str, Any], quantita_vars: Dict[str, Any]) -> None:  # type: ignore
        """Gestisce il cambio di selezione ricambi"""
        try:
            # Trova il frame dei risultati del calcolo
            calcolo_frame = None
            for widget in results_frame.winfo_children():
                if hasattr(widget, 'winfo_name') and 'calcolo' in str(widget.winfo_name()):
                    calcolo_frame = widget
                    break
            
            if calcolo_frame:
                calcolo_frame.destroy()
            
            # Crea nuovo frame calcolo
            calcolo_frame = ctk.CTkFrame(results_frame)
            calcolo_frame.pack(fill="x", padx=20, pady=20)  # type: ignore
            
            # Ottieni ricambi selezionati
            ricambi_selezionati = []
            for ricambio_id, var in ricambi_vars.items():  # type: ignore
                if var.get():  # type: ignore
                    quantita_str = quantita_vars[ricambio_id].get()  # type: ignore
                    try:
                        quantita = int(quantita_str) if quantita_str.isdigit() else 1
                    except:
                        quantita = 1
                    
                    # Trova il ricambio
                    ricambi_disponibili = self.bici_ricondizionate_controller.get_ricambi_disponibili()
                    ricambio = next((r for r in ricambi_disponibili if r['id'] == ricambio_id), None)
                    
                    if ricambio:
                        ricambi_selezionati.append({  # type: ignore
                            'nome': ricambio['nome'],
                            'prezzo_acquisto': ricambio['prezzo_acquisto'],
                            'quantita': quantita
                        })
            
            if not ricambi_selezionati:
                ctk.CTkLabel(
                    calcolo_frame,
                    text="Seleziona almeno un ricambio per calcolare i costi",
                    font=ctk.CTkFont(size=12),
                    text_color="#6B7280"
                ).pack(pady=20)  # type: ignore
                return
            
            # Calcola costi
            calcolo = self.bici_ricondizionate_controller.calcola_costo_ricondizionamento(
                bici['id'], ricambi_selezionati, con_iva
            )
            
            if 'errore' in calcolo:
                ctk.CTkLabel(
                    calcolo_frame,
                    text=f"Errore: {calcolo['errore']}",
                    font=ctk.CTkFont(size=12),
                    text_color="#EF4444"
                ).pack(pady=20)  # type: ignore
                return
            
            # Mostra risultati
            ctk.CTkLabel(
                calcolo_frame,
                text="💰 Risultati Calcolo:",
                font=ctk.CTkFont(size=14, weight="bold")
            ).pack(pady=10, anchor="w")  # type: ignore
            
            # Dettagli calcolo
            dettagli_text = f"""
Costo Base (Acquisto): €{calcolo['costo_base']:.2f}

Ricambi:
  • Senza IVA: €{calcolo['costo_ricambi_senza_iva']:.2f}
  • Con IVA: €{calcolo['costo_ricambi_con_iva']:.2f}
  • Finale: €{calcolo['costo_ricambi_finale']:.2f}

Raddoppio (Logica Officina):
  • Bicicletta: €{calcolo['costo_bici_raddoppiato']:.2f}
  • Ricambi: €{calcolo['costo_ricambi_raddoppiato']:.2f}
  • Totale: €{calcolo['costo_totale_prima_arrotondamento']:.2f}

Arrotondamento: €{calcolo['costo_totale_arrotondato']:.2f}
Margine: €{calcolo['margine']:.2f}
            """
            
            ctk.CTkLabel(
                calcolo_frame,
                text=dettagli_text.strip(),
                font=ctk.CTkFont(size=12),
                justify="left"
            ).pack(pady=10, anchor="w")  # type: ignore
            
            # Pulsanti azione
            actions_frame = ctk.CTkFrame(calcolo_frame, fg_color="transparent")
            actions_frame.pack(fill="x", pady=10)  # type: ignore
            
            # Pulsante Applica Costo
            applica_btn = ctk.CTkButton(
                actions_frame,
                text="✅ Applica Costo",
                command=lambda: self._applica_costo_calcolato(bici, calcolo['costo_totale']),
                width=150,
                height=40,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#10B981",
                hover_color="#059669"
            )
            applica_btn.pack(side="left", padx=10)  # type: ignore
            
            # Pulsante Modifica Costo
            modifica_btn = ctk.CTkButton(
                actions_frame,
                text="✏️ Modifica Costo",
                command=lambda: self._modifica_costo_manuale(bici, calcolo['costo_totale']),
                width=150,
                height=40,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#3B82F6",
                hover_color="#2563EB"
            )
            modifica_btn.pack(side="left", padx=10)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore cambio ricambi: {e}")

    def _applica_costo_calcolato(self, bici: Dict[str, Any], costo_totale: float) -> None:
        """Applica il costo calcolato alla bicicletta"""
        try:
            success = self.bici_ricondizionate_controller.aggiorna_costo_bicicletta(
                bici['id'], costo_totale, f"Costo calcolato automaticamente - {costo_totale:.2f}€"
            )
            
            if success:
                messagebox.showinfo("Successo", f"Costo aggiornato: €{costo_totale:.2f}")
                # Ricarica la lista
                self._mostra_bici_in_lavorazione()
            else:
                messagebox.showerror("Errore", "Errore nell'aggiornamento del costo")
                
        except Exception as e:
            logger.error(f"Errore applicazione costo: {e}")
            messagebox.showerror("Errore", f"Errore: {e}")

    def _modifica_costo_manuale(self, bici: Dict[str, Any], costo_suggerito: float) -> None:
        """Modifica manualmente il costo della bicicletta"""
        try:
            # Crea finestra modifica costo
            dialog = ctk.CTkToplevel(self.root)
            dialog.title("Modifica Costo Bicicletta")
            dialog.geometry("400x300")
            dialog.transient(self.root)
            dialog.grab_set()
            
            # Centra la finestra
            x = (dialog.winfo_screenwidth() // 2) - (400 // 2)
            y = (dialog.winfo_screenheight() // 2) - (300 // 2)
            dialog.geometry(f"400x300+{x}+{y}")
            
            # Titolo
            title_label = ctk.CTkLabel(
                dialog,
                text=f"✏️ Modifica Costo - {bici['marca']} {bici['modello']}",
                font=ctk.CTkFont(size=16, weight="bold")
            )
            title_label.pack(pady=15)  # type: ignore
            
            # Costo attuale
            ctk.CTkLabel(
                dialog,
                text=f"Costo Attuale: €{bici.get('costo_totale', 0):.2f}",  # type: ignore
                font=ctk.CTkFont(size=12)
            ).pack(pady=5)  # type: ignore
            
            # Costo suggerito
            ctk.CTkLabel(
                dialog,
                text=f"Costo Suggerito: €{costo_suggerito:.2f}",
                font=ctk.CTkFont(size=12),
                text_color="#10B981"
            ).pack(pady=5)  # type: ignore
            
            # Input nuovo costo
            ctk.CTkLabel(dialog, text="Nuovo Costo (€):").pack(pady=(20, 5))  # type: ignore
            nuovo_costo_entry = ctk.CTkEntry(dialog, placeholder_text="0.00")
            nuovo_costo_entry.pack(pady=5)  # type: ignore
            nuovo_costo_entry.insert(0, str(costo_suggerito))  # type: ignore
            
            # Note
            ctk.CTkLabel(dialog, text="Note:").pack(pady=(20, 5))  # type: ignore
            note_text = ctk.CTkTextbox(dialog, height=60)
            note_text.pack(pady=5, padx=20, fill="x")  # type: ignore
            
            # Pulsanti
            button_frame = ctk.CTkFrame(dialog, fg_color="transparent")
            button_frame.pack(pady=20)  # type: ignore
            
            # Pulsante Salva
            save_btn = ctk.CTkButton(
                button_frame,
                text="💾 Salva",
                command=lambda: self._salva_costo_modificato(
                    bici, nuovo_costo_entry.get(), note_text.get("1.0", "end-1c"), dialog  # type: ignore
                ),
                width=100,
                height=40,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#10B981",
                hover_color="#059669"
            )
            save_btn.pack(side="left", padx=10)  # type: ignore
            
            # Pulsante Annulla
            cancel_btn = ctk.CTkButton(
                button_frame,
                text="❌ Annulla",
                command=dialog.destroy,
                width=100,
                height=40,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#6B7280",
                hover_color="#4B5563"
            )
            cancel_btn.pack(side="left", padx=10)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore modifica costo manuale: {e}")
            messagebox.showerror("Errore", f"Errore: {e}")

    def _salva_costo_modificato(self, bici: Dict[str, Any], nuovo_costo_str: str, note: str, dialog: Any) -> None:
        """Salva il costo modificato"""
        try:
            try:
                nuovo_costo = float(nuovo_costo_str)
                if nuovo_costo < 0:
                    raise ValueError("Costo deve essere positivo")
            except ValueError:
                messagebox.showerror("Errore", "Costo non valido")
                return
            
            success = self.bici_ricondizionate_controller.aggiorna_costo_bicicletta(
                bici['id'], nuovo_costo, note
            )
            
            if success:
                messagebox.showinfo("Successo", f"Costo aggiornato: €{nuovo_costo:.2f}")
                dialog.destroy()
                # Ricarica la lista
                self._mostra_bici_in_lavorazione()
            else:
                messagebox.showerror("Errore", "Errore nell'aggiornamento del costo")
                
        except Exception as e:
            logger.error(f"Errore salvataggio costo modificato: {e}")
            messagebox.showerror("Errore", f"Errore: {e}")

    def _modifica_costo_bicicletta(self, bici: Dict[str, Any]) -> None:
        """Modifica il costo di una bicicletta"""
        self._modifica_costo_manuale(bici, bici.get('costo_totale', 0))  # type: ignore

    def _mostra_raccomandazioni_valutazione(self, parent_dialog: Any, raccomandazioni: Dict[str, Any], bici_id: int) -> None:
        """Mostra le raccomandazioni di valutazione e chiede conferma"""
        try:
            # Crea finestra raccomandazioni
            rec_dialog = ctk.CTkToplevel(parent_dialog)
            rec_dialog.title("Raccomandazioni Valutazione")
            rec_dialog.geometry("600x500")
            rec_dialog.transient(parent_dialog)
            rec_dialog.grab_set()
            
            # Centra la finestra
            x = (rec_dialog.winfo_screenwidth() // 2) - (600 // 2)
            y = (rec_dialog.winfo_screenheight() // 2) - (500 // 2)
            rec_dialog.geometry(f"600x500+{x}+{y}")
            
            # Titolo
            title_label = ctk.CTkLabel(
                rec_dialog,
                text="🔍 Raccomandazioni Valutazione",
                font=ctk.CTkFont(size=18, weight="bold")
            )
            title_label.pack(pady=15, padx=15, anchor="w")  # type: ignore
            
            # Info bicicletta
            info_frame = ctk.CTkFrame(rec_dialog)
            info_frame.pack(fill="x", padx=15, pady=10)  # type: ignore
            
            ctk.CTkLabel(info_frame, text=f"Bicicletta: {raccomandazioni['marca']} {raccomandazioni['modello']}", 
                        font=ctk.CTkFont(size=14, weight="bold")).pack(pady=5, padx=10, anchor="w")  # type: ignore
            ctk.CTkLabel(info_frame, text=f"Colore: {raccomandazioni.get('colore', 'N/A')}").pack(pady=2, padx=10, anchor="w")  # type: ignore
            ctk.CTkLabel(info_frame, text=f"Stato: {raccomandazioni['stato_valutazione']}").pack(pady=2, padx=10, anchor="w")  # type: ignore
            
            # Messaggio raccomandazione
            msg_frame = ctk.CTkFrame(rec_dialog)
            msg_frame.pack(fill="x", padx=15, pady=10)  # type: ignore
            
            ctk.CTkLabel(msg_frame, text="Raccomandazione:", font=ctk.CTkFont(size=12, weight="bold")).pack(pady=5, padx=10, anchor="w")  # type: ignore
            ctk.CTkLabel(msg_frame, text=raccomandazioni['messaggio'], 
                        font=ctk.CTkFont(size=11)).pack(pady=2, padx=10, anchor="w")  # type: ignore
            
            # Azioni disponibili
            actions_frame = ctk.CTkFrame(rec_dialog)
            actions_frame.pack(fill="x", padx=15, pady=10)  # type: ignore
            
            ctk.CTkLabel(actions_frame, text="Azioni Disponibili:", font=ctk.CTkFont(size=12, weight="bold")).pack(pady=5, padx=10, anchor="w")  # type: ignore
            
            for azione in raccomandazioni['azioni_disponibili']:
                ctk.CTkLabel(actions_frame, text=f"• {azione}").pack(pady=1, padx=10, anchor="w")  # type: ignore
            
            # Pulsanti azione
            button_frame = ctk.CTkFrame(rec_dialog)
            button_frame.pack(fill="x", padx=15, pady=15)  # type: ignore
            
            if raccomandazioni['percorso_raccomandato'] == 'vendita_diretta':
                # Pulsante per vendita diretta
                action_btn = ctk.CTkButton(
                    button_frame,
                    text="✅ Conferma Vendita Diretta",
                    command=lambda: self._conferma_vendita_diretta(rec_dialog, parent_dialog, bici_id),
                    width=200,
                    height=40,
                    font=ctk.CTkFont(size=12, weight="bold"),
                    fg_color="#059669",
                    hover_color="#047857"
                )
                action_btn.pack(side="left", padx=10, pady=10)  # type: ignore
                
            elif raccomandazioni['percorso_raccomandato'] == 'ricondizionamento':
                # Pulsante per spostare a ricondizionate
                action_btn = ctk.CTkButton(
                    button_frame,
                    text="🔧 Sposta a Ricondizionate",
                    command=lambda: self._conferma_spostamento_ricondizionate(rec_dialog, parent_dialog, bici_id),
                    width=200,
                    height=40,
                    font=ctk.CTkFont(size=12, weight="bold"),
                    fg_color="#dc2626",
                    hover_color="#b91c1c"
                )
                action_btn.pack(side="left", padx=10, pady=10)  # type: ignore
            
            # Pulsante Mantieni in Usate
            keep_btn = ctk.CTkButton(
                button_frame,
                text="📋 Mantieni in Usate",
                command=lambda: self._mantieni_in_usate(rec_dialog, parent_dialog, bici_id),
                width=150,
                height=40,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#6B7280",
                hover_color="#4B5563"
            )
            keep_btn.pack(side="right", padx=10, pady=10)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore mostrazione raccomandazioni: {e}")
            messagebox.showerror("Errore", f"Errore nella visualizzazione: {e}")

    def _conferma_vendita_diretta(self, rec_dialog: Any, parent_dialog: Any, bici_id: int) -> None:
        """Conferma spostamento a vendita diretta"""
        try:
            success = self.bici_usate_controller.sposta_a_vendita_diretta(bici_id)
            if success:
                messagebox.showinfo("Successo", "Bicicletta spostata a vendita diretta!")
                rec_dialog.destroy()
                parent_dialog.destroy()
            else:
                messagebox.showerror("Errore", "Errore nello spostamento a vendita diretta")
        except Exception as e:
            logger.error(f"Errore conferma vendita diretta: {e}")
            messagebox.showerror("Errore", f"Errore: {e}")

    def _conferma_spostamento_ricondizionate(self, rec_dialog: Any, parent_dialog: Any, bici_id: int) -> None:
        """Conferma spostamento a ricondizionate"""
        try:
            # Inizializza controller ricondizionate se non esiste
            if not hasattr(self, 'bici_ricondizionate_controller'):
                from src.modules.biciclette.bici_ricondizionate_controller import (
                    BiciRicondizionateController
                )
                self.bici_ricondizionate_controller = BiciRicondizionateController("data")
            
            success = self.bici_usate_controller.sposta_a_ricondizionate(bici_id, self.bici_ricondizionate_controller)
            if success:
                messagebox.showinfo("Successo", "Bicicletta spostata a ricondizionate!")
                rec_dialog.destroy()
                parent_dialog.destroy()
            else:
                messagebox.showerror("Errore", "Errore nello spostamento a ricondizionate")
        except Exception as e:
            logger.error(f"Errore conferma spostamento ricondizionate: {e}")
            messagebox.showerror("Errore", f"Errore: {e}")

    def _mantieni_in_usate(self, rec_dialog: Any, parent_dialog: Any, bici_id: int) -> None:
        """Mantiene la bicicletta in usate"""
        try:
            messagebox.showinfo("Info", "Bicicletta mantenuta in categoria usate")
            rec_dialog.destroy()
            parent_dialog.destroy()
        except Exception as e:
            logger.error(f"Errore mantenimento in usate: {e}")
            messagebox.showerror("Errore", f"Errore: {e}")

    # ===== GESTIONE BICI RICONDIZIONATE =====

    def _mostra_bici_in_sospeso(self):
        """Mostra biciclette in sospeso"""
        try:
            # Inizializza controller se non esiste
            if not hasattr(self, 'bici_ricondizionate_controller'):
                from src.modules.biciclette.bici_ricondizionate_controller import BiciRicondizionateController
                self.bici_ricondizionate_controller = BiciRicondizionateController("data")
            
            # Ottieni biciclette in sospeso (non completate)
            biciclette = self.bici_ricondizionate_controller.get_biciclette(completate=False)
            
            # Filtra per stato "Sospeso" o simili
            bici_sospeso = [bici for bici in biciclette if 
                           bici.get('stato_ricondizionamento', '').lower() in  # type: ignore
                           ['sospeso', 'in sospeso', 'pausa', 'fermo']]
            
            self._mostra_lista_bici_ricondizionate(
                bici_sospeso, 
                "⏸️ Biciclette in Sospeso",
                "Biciclette con lavori temporaneamente sospesi"
            )
            
        except Exception as e:
            logger.error(f"Errore mostrazione bici in sospeso: {e}")
            messagebox.showerror("Errore", f"Errore nel recupero bici in sospeso: {e}")

    def _mostra_bici_in_lavorazione(self):
        """Mostra biciclette in lavorazione"""
        try:
            # Inizializza controller se non esiste
            if not hasattr(self, 'bici_ricondizionate_controller'):
                from src.modules.biciclette.bici_ricondizionate_controller import BiciRicondizionateController
                self.bici_ricondizionate_controller = BiciRicondizionateController("data")
            
            # Ottieni biciclette in lavorazione (non completate)
            biciclette = self.bici_ricondizionate_controller.get_biciclette(completate=False)
            
            # Filtra per stato "In lavorazione" o simili
            bici_lavorazione = [bici for bici in biciclette if 
                              bici.get('stato_ricondizionamento', '').lower() in  # type: ignore
                              ['in lavorazione', 'iniziato', 'in corso', 'attivo']]
            
            self._mostra_lista_bici_ricondizionate_con_costi(
                bici_lavorazione, 
                "🔨 Biciclette in Lavorazione",
                "Biciclette attualmente in fase di ricondizionamento"
            )
            
        except Exception as e:
            logger.error(f"Errore mostrazione bici in lavorazione: {e}")
            messagebox.showerror("Errore", f"Errore nel recupero bici in lavorazione: {e}")

    def _mostra_bici_da_vendere(self):
        """Mostra biciclette pronte per la vendita"""
        try:
            # Inizializza controller se non esiste
            if not hasattr(self, 'bici_ricondizionate_controller'):
                from src.modules.biciclette.bici_ricondizionate_controller import BiciRicondizionateController
                self.bici_ricondizionate_controller = BiciRicondizionateController("data")
            
            # Ottieni biciclette completate
            biciclette = self.bici_ricondizionate_controller.get_biciclette(completate=True)
            
            self._mostra_lista_bici_ricondizionate(
                biciclette, 
                "💰 Biciclette da Mettere in Vendita",
                "Biciclette completate e pronte per la vendita"
            )
            
        except Exception as e:
            logger.error(f"Errore mostrazione bici da vendere: {e}")
            messagebox.showerror("Errore", f"Errore nel recupero bici da vendere: {e}")

    def _mostra_lista_bici_ricondizionate(self, biciclette: List[Dict[str, Any]], titolo: str, sottotitolo: str) -> None:
        """Mostra una lista di biciclette ricondizionate"""
        try:
            # Pulisce il frame del contenuto
            if self.tab_content_frame:
                for widget in self.tab_content_frame.winfo_children():  # type: ignore
                    widget.destroy()  # type: ignore

            # Titolo
            title_label = ctk.CTkLabel(
                self.tab_content_frame,
                text=titolo,
                font=ctk.CTkFont(size=24, weight="bold")
            )
            title_label.pack(pady=20)  # type: ignore

            # Sottotitolo
            subtitle_label = ctk.CTkLabel(
                self.tab_content_frame,
                text=sottotitolo,
                font=ctk.CTkFont(size=16)
            )
            subtitle_label.pack(pady=(0, 30))  # type: ignore

            if not biciclette:
                # Nessuna bicicletta
                no_bici_label = ctk.CTkLabel(
                    self.tab_content_frame,
                    text="Nessuna bicicletta trovata",
                    font=ctk.CTkFont(size=16),
                    text_color="#6B7280"
                )
                no_bici_label.pack(pady=50)  # type: ignore
            else:
                # Frame scrollabile per la lista
                scroll_frame = ctk.CTkScrollableFrame(self.tab_content_frame, height=400)
                scroll_frame.pack(fill="both", expand=True, padx=20, pady=20)  # type: ignore

                # Mostra ogni bicicletta
                for bici in biciclette:
                    self._create_bici_ricondizionata_widget(scroll_frame, bici)

            # Pulsanti di controllo
            button_frame = ctk.CTkFrame(self.tab_content_frame, fg_color="transparent")
            button_frame.pack(pady=20)  # type: ignore

            # Pulsante Torna indietro
            back_btn = ctk.CTkButton(
                button_frame,
                text="⬅️ Torna Indietro",
                command=self._seleziona_bici_ricondizionate if hasattr(self, '_seleziona_bici_ricondizionate') else lambda: None,  # type: ignore
                width=200,
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#6B7280",
                hover_color="#4B5563"
            )
            back_btn.pack(side="left", padx=10)  # type: ignore

            # Pulsante Chiudi tab
            close_btn = ctk.CTkButton(
                button_frame,
                text="❌ Chiudi Tab",
                command=lambda: self.tab_manager.close_tab("nuovo_lavoro") if self.tab_manager else None,  # type: ignore
                width=200,
                height=40,
                font=ctk.CTkFont(size=14, weight="bold"),
                fg_color="#DC2626",
                hover_color="#B91C1C"
            )
            close_btn.pack(side="left", padx=10)  # type: ignore

        except Exception as e:
            logger.error(f"Errore mostrazione lista bici ricondizionate: {e}")
            messagebox.showerror("Errore", f"Errore nella visualizzazione: {e}")

    def _create_bici_ricondizionata_widget(self, parent: Any, bici: Dict[str, Any]) -> None:
        """Crea un widget per una bicicletta ricondizionata"""
        try:
            # Frame per la bicicletta
            bici_frame = ctk.CTkFrame(parent)
            bici_frame.pack(fill="x", padx=10, pady=10)  # type: ignore

            # Informazioni principali
            info_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            info_frame.pack(fill="x", padx=15, pady=10)  # type: ignore

            # Marca e modello
            marca_modello = ctk.CTkLabel(
                info_frame,
                text=f"{bici['marca']} {bici['modello']}",
                font=ctk.CTkFont(size=16, weight="bold")
            )
            marca_modello.pack(anchor="w")  # type: ignore

            # Codice e stato
            codice_stato = ctk.CTkLabel(
                info_frame,
                text=f"Codice: {bici['codice']} | Stato: {bici.get('stato_ricondizionamento', 'N/A')}",  # type: ignore
                font=ctk.CTkFont(size=12)
            )
            codice_stato.pack(anchor="w")  # type: ignore

            # Dettagli
            dettagli = []
            if bici.get('anno'):  # type: ignore
                dettagli.append(f"Anno: {bici['anno']}")  # type: ignore
            if bici.get('colore'):  # type: ignore
                dettagli.append(f"Colore: {bici['colore']}")  # type: ignore
            if bici.get('taglia'):  # type: ignore
                dettagli.append(f"Taglia: {bici['taglia']}")  # type: ignore
            
            if dettagli:
                dettagli_label = ctk.CTkLabel(
                    info_frame,
                    text=" | ".join(str(d) for d in dettagli),  # type: ignore
                    font=ctk.CTkFont(size=11),
                    text_color="#6B7280"
                )
                dettagli_label.pack(anchor="w")  # type: ignore

            # Costi
            costi_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            costi_frame.pack(fill="x", padx=15, pady=(0, 10))  # type: ignore

            costo_acquisto = bici.get('prezzo_acquisto', 0)  # type: ignore
            costo_totale = bici.get('costo_totale', 0)  # type: ignore
            prezzo_vendita = bici.get('prezzo_vendita', 0)  # type: ignore

            ctk.CTkLabel(
                costi_frame,
                text=f"Acquisto: €{costo_acquisto:.2f} | Totale: €{costo_totale:.2f} | Vendita: €{prezzo_vendita:.2f}",
                font=ctk.CTkFont(size=11, weight="bold")
            ).pack(anchor="w")  # type: ignore

            # Pulsanti azione
            actions_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            actions_frame.pack(fill="x", padx=15, pady=(0, 10))  # type: ignore

            # Pulsante Dettagli
            dettagli_btn = ctk.CTkButton(
                actions_frame,
                text="📋 Dettagli",
                command=lambda: self._mostra_dettagli_bici_ricondizionata(bici),
                width=100,
                height=30,
                font=ctk.CTkFont(size=11)
            )
            dettagli_btn.pack(side="left", padx=5)  # type: ignore

            # Pulsante Modifica
            modifica_btn = ctk.CTkButton(
                actions_frame,
                text="✏️ Modifica",
                command=lambda: self._modifica_bici_ricondizionata(bici),
                width=100,
                height=30,
                font=ctk.CTkFont(size=11)
            )
            modifica_btn.pack(side="left", padx=5)  # type: ignore

            # Pulsante Elimina
            elimina_btn = ctk.CTkButton(
                actions_frame,
                text="🗑️ Elimina",
                command=lambda: self._elimina_bici_ricondizionata(bici),
                width=100,
                height=30,
                font=ctk.CTkFont(size=11),
                fg_color="#DC2626",
                hover_color="#B91C1C"
            )
            elimina_btn.pack(side="left", padx=5)  # type: ignore

        except Exception as e:
            logger.error(f"Errore creazione widget bici ricondizionata: {e}")

    def _mostra_dettagli_bici_ricondizionata(self, bici: Dict[str, Any]) -> None:
        """Mostra i dettagli di una bicicletta ricondizionata"""
        try:
            # Crea finestra dettagli
            dialog = ctk.CTkToplevel(self.root)
            dialog.title("Dettagli Bicicletta Ricondizionata")
            dialog.geometry("600x500")
            dialog.transient(self.root)
            dialog.grab_set()
            
            # Centra la finestra
            x = (dialog.winfo_screenwidth() // 2) - (600 // 2)
            y = (dialog.winfo_screenheight() // 2) - (500 // 2)
            dialog.geometry(f"600x500+{x}+{y}")
            
            # Titolo
            title_label = ctk.CTkLabel(
                dialog,
                text=f"📋 {bici['marca']} {bici['modello']}",
                font=ctk.CTkFont(size=18, weight="bold")
            )
            title_label.pack(pady=15, padx=15, anchor="w")  # type: ignore
            
            # Frame per i dettagli
            details_frame = ctk.CTkScrollableFrame(dialog, height=350)
            details_frame.pack(fill="both", expand=True, padx=15, pady=10)  # type: ignore
            
            # Informazioni dettagliate
            info_text = f"""
Codice: {bici['codice']}
Marca: {bici['marca']}
Modello: {bici['modello']}
Anno: {bici.get('anno', 'N/A')}  # type: ignore
Colore: {bici.get('colore', 'N/A')}  # type: ignore
Taglia: {bici.get('taglia', 'N/A')}  # type: ignore
Telaio: {bici.get('telaio', 'N/A')}  # type: ignore

Stato Ricondizionamento: {bici.get('stato_ricondizionamento', 'N/A')}  # type: ignore
Descrizione: {bici.get('descrizione', 'N/A')}  # type: ignore

Prezzo Acquisto: €{bici.get('prezzo_acquisto', 0):.2f}  # type: ignore
Costo Ricambi: €{bici.get('costo_ricambi', 0):.2f}  # type: ignore
Costo Manodopera: €{bici.get('costo_manodopera', 0):.2f}  # type: ignore
Costo Totale: €{bici.get('costo_totale', 0):.2f}  # type: ignore
Prezzo Vendita: €{bici.get('prezzo_vendita', 0):.2f}  # type: ignore
Margine: €{bici.get('margine', 0):.2f}  # type: ignore

Data Acquisto: {bici.get('data_acquisto', 'N/A')}  # type: ignore
Data Inizio: {bici.get('data_inizio_ricondizionamento', 'N/A')}  # type: ignore
Data Fine: {bici.get('data_fine_ricondizionamento', 'N/A')}  # type: ignore
Completato: {'Sì' if bici.get('completato') else 'No'}  # type: ignore

Note: {bici.get('note', 'N/A')}  # type: ignore
            """
            
            details_label = ctk.CTkLabel(
                details_frame,
                text=info_text.strip(),
                font=ctk.CTkFont(size=12),
                justify="left"
            )
            details_label.pack(anchor="w", padx=10, pady=10)  # type: ignore
            
            # Pulsante Chiudi
            close_btn = ctk.CTkButton(
                dialog,
                text="❌ Chiudi",
                command=dialog.destroy,
                width=100,
                height=40,
                font=ctk.CTkFont(size=12, weight="bold")
            )
            close_btn.pack(pady=15)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore mostrazione dettagli bici ricondizionata: {e}")
            messagebox.showerror("Errore", f"Errore nella visualizzazione dettagli: {e}")

    def _modifica_bici_ricondizionata(self, bici: Dict[str, Any]) -> None:
        """Modifica una bicicletta ricondizionata"""
        messagebox.showinfo("Info", "Funzionalità di modifica in fase di sviluppo")

    def _elimina_bici_ricondizionata(self, bici: Dict[str, Any]) -> None:
        """Elimina una bicicletta ricondizionata"""
        try:
            result = messagebox.askyesno(
                "Conferma Eliminazione",
                f"Sei sicuro di voler eliminare la bicicletta {bici['marca']} {bici['modello']}?"
            )
            
            if result:
                # Inizializza controller se non esiste
                if not hasattr(self, 'bici_ricondizionate_controller'):
                    from src.modules.biciclette.bici_ricondizionate_controller import BiciRicondizionateController
                    self.bici_ricondizionate_controller = BiciRicondizionateController("data")
                
                success = self.bici_ricondizionate_controller.elimina_bicicletta(bici['id'])
                if success:
                    messagebox.showinfo("Successo", "Bicicletta eliminata con successo!")
                    # Ricarica la lista
                    self._mostra_bici_in_sospeso()  # O il metodo appropriato
                else:
                    messagebox.showerror("Errore", "Errore nell'eliminazione della bicicletta")
        except Exception as e:
            logger.error(f"Errore eliminazione bici ricondizionata: {e}")
            messagebox.showerror("Errore", f"Errore nell'eliminazione: {e}")

    def _torna_al_workflow_ricondizionate(self) -> None:
        """Torna al workflow delle biciclette"""
        try:
            if hasattr(self, '_show_biciclette_content'):
                self._show_biciclette_content()  # type: ignore
        except Exception as e:
            logger.error(f"Errore ritorno al workflow: {e}")
            messagebox.showerror("Errore", f"Errore nel ritorno al workflow: {e}")

    def _salva_bicicletta_usata(self, dialog: Any, codice_entry: Any, marca_entry: Any, modello_entry: Any, 
                               prezzo_entry: Any, anno_entry: Any, colore_entry: Any, taglia_entry: Any, 
                               stato_combo: Any, note_text: Any) -> None:
        """Salva una nuova bicicletta usata (metodo legacy)"""
        try:
            # Validazione campi obbligatori
            codice = codice_entry.get().strip()  # type: ignore
            marca = marca_entry.get().strip()  # type: ignore
            modello = modello_entry.get().strip()  # type: ignore
            prezzo_str = prezzo_entry.get().strip()  # type: ignore
            
            if not codice or not marca or not modello or not prezzo_str:
                messagebox.showwarning("Attenzione", "Compila tutti i campi obbligatori")
                return
            
            try:
                prezzo_acquisto = float(prezzo_str)
            except ValueError:
                messagebox.showerror("Errore", "Prezzo acquisto non valido")
                return
            
            # Inizializza controller bici usate se non esiste
            if not hasattr(self, 'bici_usate_controller'):
                from src.modules.biciclette.bici_usate_controller import BiciUsateController
                self.bici_usate_controller = BiciUsateController("data", self.app_controller)
            
            # Ottieni altri campi
            anno = anno_entry.get().strip()  # type: ignore
            anno_int = int(anno) if anno and anno.isdigit() else None
            
            colore = colore_entry.get().strip()  # type: ignore
            taglia = taglia_entry.get().strip()  # type: ignore
            stato_generale = stato_combo.get()  # type: ignore
            note = note_text.get("1.0", "end-1c").strip()  # type: ignore
            
            # Aggiungi bicicletta
            success = self.bici_usate_controller.aggiungi_bicicletta(
                codice=codice,
                marca=marca,
                modello=modello,
                anno=anno_int,
                colore=colore,
                taglia=taglia,
                stato_generale=stato_generale,
                prezzo_acquisto=prezzo_acquisto,
                note=note
            )
            
            if success:
                messagebox.showinfo("Successo", f"Bicicletta '{marca} {modello}' aggiunta con successo!")
                dialog.destroy()
            else:
                messagebox.showerror("Errore", "Errore nel salvataggio della bicicletta")
                
        except Exception as e:
            logger.error(f"Errore salvataggio bicicletta usata: {e}")
            messagebox.showerror("Errore", f"Errore nel salvataggio: {e}")

    def _create_bici_widget(self, parent_frame: Any, bici: Dict[str, Any]) -> None:
        """Crea il widget per una bicicletta nel catalogo"""
        try:
            # Frame per la bicicletta
            bici_frame = ctk.CTkFrame(parent_frame)
            bici_frame.pack(fill="x", pady=5, padx=5)  # type: ignore
            
            # Informazioni principali
            info_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            info_frame.pack(fill="x", padx=10, pady=10)  # type: ignore
            
            # Codice e stato
            header_frame = ctk.CTkFrame(info_frame, fg_color="transparent")
            header_frame.pack(fill="x")  # type: ignore
            
            codice_label = ctk.CTkLabel(
                header_frame,
                text=f"#{bici['codice']}",
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color="#059669"
            )
            codice_label.pack(side="left")  # type: ignore
            
            stato_label = ctk.CTkLabel(
                header_frame,
                text="🟢 Disponibile" if not bici['venduta'] else "🔴 Venduta",
                font=ctk.CTkFont(size=12),
                text_color="#059669" if not bici['venduta'] else "#DC2626"
            )
            stato_label.pack(side="right")  # type: ignore
            
            # Marca e modello
            marca_modello = ctk.CTkLabel(
                info_frame,
                text=f"{bici['marca']} {bici['modello']}",
                font=ctk.CTkFont(size=16, weight="bold")
            )
            marca_modello.pack(anchor="w", pady=(5, 0))  # type: ignore
            
            # Dettagli
            dettagli = []
            if bici['anno']:
                dettagli.append(f"Anno: {bici['anno']}")  # type: ignore
            if bici['colore']:
                dettagli.append(f"Colore: {bici['colore']}")  # type: ignore
            if bici['taglia']:
                dettagli.append(f"Taglia: {bici['taglia']}")  # type: ignore
            if bici['stato_generale']:
                dettagli.append(f"Stato: {bici['stato_generale']}")  # type: ignore
            
            if dettagli:
                dettagli_label = ctk.CTkLabel(
                    info_frame,
                    text=" • ".join(str(d) for d in dettagli),  # type: ignore
                    font=ctk.CTkFont(size=12),
                    text_color="#6B7280"
                )
                dettagli_label.pack(anchor="w", pady=(2, 0))  # type: ignore
            
            # Costi
            costi_frame = ctk.CTkFrame(info_frame, fg_color="transparent")
            costi_frame.pack(fill="x", pady=(10, 0))  # type: ignore
            
            costo_acquisto = ctk.CTkLabel(
                costi_frame,
                text=f"Acquisto: €{bici['prezzo_acquisto']:.2f}",
                font=ctk.CTkFont(size=12)
            )
            costo_acquisto.pack(side="left")  # type: ignore
            
            costo_totale = ctk.CTkLabel(
                costi_frame,
                text=f"Totale: €{bici['costo_totale']:.2f}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color="#059669"
            )
            costo_totale.pack(side="right")  # type: ignore
            
            # Pulsanti azioni
            actions_frame = ctk.CTkFrame(bici_frame, fg_color="transparent")
            actions_frame.pack(fill="x", padx=10, pady=(0, 10))  # type: ignore
            
            # Pulsante Lavori
            lavori_btn = ctk.CTkButton(
                actions_frame,
                text="🔧 Lavori",
                command=lambda: self._gestisci_lavori_bici(bici['id']) if hasattr(self, '_gestisci_lavori_bici') else None,  # type: ignore
                width=80,
                height=30,
                font=ctk.CTkFont(size=10)
            )
            lavori_btn.pack(side="left", padx=2)  # type: ignore
            
            # Pulsante Preventivo
            preventivo_btn = ctk.CTkButton(
                actions_frame,
                text="📄 Preventivo",
                command=lambda: self._crea_preventivo_bici(bici['id']) if hasattr(self, '_crea_preventivo_bici') else None,  # type: ignore
                width=80,
                height=30,
                font=ctk.CTkFont(size=10)
            )
            preventivo_btn.pack(side="left", padx=2)  # type: ignore
            
            # Pulsante Modifica
            modifica_btn = ctk.CTkButton(
                actions_frame,
                text="✏️ Modifica",
                command=lambda: self._modifica_bici_usata(bici['id']) if hasattr(self, '_modifica_bici_usata') else None,  # type: ignore
                width=80,
                height=30,
                font=ctk.CTkFont(size=10)
            )
            modifica_btn.pack(side="left", padx=2)  # type: ignore
            
            # Pulsante Elimina
            elimina_btn = ctk.CTkButton(
                actions_frame,
                text="❌ Elimina",
                command=lambda: self._elimina_bici_usata(bici['id']) if hasattr(self, '_elimina_bici_usata') else None,  # type: ignore
                width=80,
                height=30,
                font=ctk.CTkFont(size=10),
                fg_color="#DC2626",
                hover_color="#B91C1C"
            )
            elimina_btn.pack(side="right", padx=2)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore creazione widget bicicletta: {e}")


    def _avvia_restauro(self):
        """Avvia un restauro - mostra le bici in sospeso"""
        try:
            # Controlla se la GUI Ã¨ stata caricata
            if not hasattr(self, 'bici_restaurate_gui') or self.bici_restaurate_gui is None:
                # Carica la GUI se non Ã¨ ancora stata caricata
                self.bici_restaurate_gui = BiciRestaurateGUI(self.root, self.bici_restaurate_controller, self)
            
            self.bici_restaurate_gui.mostra_avvia_restauro()
        except Exception as e:
            logger.error(f"Errore avvio restauro: {e}")
            messagebox.showerror("Errore", f"Errore nell'avvio del restauro: {e}")

    def _mostra_restauri_in_corso(self):
        """Mostra i restauri in corso d'opera"""
        try:
            # Controlla se la GUI Ã¨ stata caricata
            if not hasattr(self, 'bici_restaurate_gui') or self.bici_restaurate_gui is None:
                self.bici_restaurate_gui = BiciRestaurateGUI(self.root, self.bici_restaurate_controller, self)
            
            self.bici_restaurate_gui.mostra_restauri_in_corso()
        except Exception as e:
            logger.error(f"Errore mostra restauri in corso: {e}")
            messagebox.showerror("Errore", f"Errore nella visualizzazione dei restauri: {e}")

    def _metti_in_vendita_restaurata(self):
        """Mette in vendita una bicicletta restaurata"""
        try:
            # Controlla se la GUI Ã¨ stata caricata
            if not hasattr(self, 'bici_restaurate_gui') or self.bici_restaurate_gui is None:
                self.bici_restaurate_gui = BiciRestaurateGUI(self.root, self.bici_restaurate_controller, self)
            
            self.bici_restaurate_gui.metti_in_vendita()
        except Exception as e:
            logger.error(f"Errore metti in vendita: {e}")
            messagebox.showerror("Errore", f"Errore nel mettere in vendita: {e}")

    def _torna_al_workflow_restauro(self):
        """Torna al workflow nuovo lavoro"""
        try:
            # Controlla se la GUI Ã¨ stata caricata
            if not hasattr(self, 'bici_restaurate_gui') or self.bici_restaurate_gui is None:
                self.bici_restaurate_gui = BiciRestaurateGUI(self.root, self.bici_restaurate_controller, self)
            
            self.bici_restaurate_gui.torna_al_workflow()
        except Exception as e:
            logger.error(f"Errore ritorno workflow: {e}")
            messagebox.showerror("Errore", f"Errore nel ritorno al workflow: {e}")

    def _apri_guida_restauri_main(self):
        """Apre la guida per i restauri dal main"""
        if self.guida_manager:
            self.guida_manager.mostra_guida_restauri()

    def _show_riparazioni_submenu(self):
        """Mostra il sottomenu per le riparazioni"""
        # Pulisce il frame del contenuto
        if self.tab_content_frame:
            for widget in self.tab_content_frame.winfo_children():
                widget.destroy()

        # Titolo
        title_label = ctk.CTkLabel(
            self.tab_content_frame,
            text="🔧 Gestione Riparazioni",
            font=ctk.CTkFont(size=24, weight="bold")
        )
        title_label.pack(pady=20)  # type: ignore

        # Sottotitolo
        subtitle_label = ctk.CTkLabel(
            self.tab_content_frame,
            text="Scegli l'operazione da effettuare:",
            font=ctk.CTkFont(size=14)
        )
        subtitle_label.pack(pady=(0, 30))  # type: ignore

        # Container per i pulsanti principali
        main_buttons_frame = ctk.CTkFrame(self.tab_content_frame, fg_color="transparent")
        main_buttons_frame.pack(expand=True, fill="both", padx=50)  # type: ignore

        # Pulsante Gestione Clienti
        clienti_btn = ctk.CTkButton(
            main_buttons_frame,
            text="👥 GESTIONE CLIENTI\n\nVisualizza e gestisci\nla lista dei clienti",
            command=self.apri_gestione_clienti,
            width=300,
            height=120,
            font=ctk.CTkFont(size=16, weight="bold"),
            fg_color="#059669",
            hover_color="#047857",
            corner_radius=15
        )
        clienti_btn.pack(pady=20)  # type: ignore

        # Pulsante Nuova Riparazione
        nuova_riparazione_btn = ctk.CTkButton(
            main_buttons_frame,
            text="🔧 NUOVA RIPARAZIONE\n\nCrea un nuovo lavoro\ndi riparazione",
            command=self._apri_nuova_riparazione if hasattr(self, '_apri_nuova_riparazione') else lambda: None,  # type: ignore
            width=300,
            height=120,
            font=ctk.CTkFont(size=16, weight="bold"),
            fg_color="#DC2626",
            hover_color="#B91C1C",
            corner_radius=15
        )
        nuova_riparazione_btn.pack(pady=20)  # type: ignore

        # Container per i pulsanti di navigazione
        nav_buttons_frame = ctk.CTkFrame(self.tab_content_frame, fg_color="transparent")
        nav_buttons_frame.pack(fill="x", padx=50, pady=(30, 20))  # type: ignore

        # Pulsante Torna al Nuovo Lavoro
        back_btn = ctk.CTkButton(
            nav_buttons_frame,
            text="← Torna al Nuovo Lavoro",
            command=lambda: self.tab_manager.close_tab("nuovo_lavoro"),  # type: ignore
            width=200,
            height=50,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#6B7280",
            hover_color="#4B5563",
            corner_radius=10
        )
        back_btn.pack(side="left", padx=10)  # type: ignore

        # Pulsante Guida
        guida_btn = ctk.CTkButton(
            nav_buttons_frame,
            text="📖 Guida",
            command=lambda: self.guida_manager.mostra_guida_riparazioni() if self.guida_manager else None,
            width=200,
            height=50,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#059669",
            hover_color="#047857",
            corner_radius=10
        )
        guida_btn.pack(side="right", padx=10)  # type: ignore

    def _apri_guida_riparazioni(self):
        """Apre la guida per le riparazioni"""
        if self.guida_manager:
            self.guida_manager.mostra_guida_riparazioni()

    def _create_riparazione_content(self):
        """Crea il contenuto per la tab riparazione"""
        try:
            from src.gui.riparazioni_gui import RiparazioniGUI
            # Pulisce il frame del contenuto
            if self.tab_content_frame:
                for widget in self.tab_content_frame.winfo_children():
                    widget.destroy()
            
            # Crea la GUI riparazioni integrata
            riparazioni_gui = RiparazioniGUI(
                parent=self.tab_content_frame,
                controller=self.riparazioni_controller,
                inventario_callback=self._apri_inventario_per_ricambi
            )
            
            # Crea il contenuto della riparazione direttamente nel frame
            riparazioni_gui.create_riparazione_content()
            
            # Aggiungi pulsante per chiudere la tab
            self._add_chiudi_tab_button()
            
        except Exception as e:
            logger.error(f"Errore creazione contenuto riparazione: {e}")
            messagebox.showerror("Errore", f"Errore nella creazione del contenuto: {e}")
    
    def _add_chiudi_tab_button(self):
        """Aggiunge un pulsante per chiudere la tab riparazione"""
        try:
            # Crea un frame per i pulsanti di controllo
            control_frame = ctk.CTkFrame(self.tab_content_frame)
            control_frame.pack(fill="x", padx=20, pady=10, side="bottom")  # type: ignore
            
            # Pulsante Chiudi Tab
            chiudi_btn = ctk.CTkButton(
                control_frame,
                text="❌ Chiudi Tab",
                command=lambda: self.tab_manager.close_tab("nuova_riparazione"),  # type: ignore
                width=120,
                height=40,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#DC2626",
                hover_color="#B91C1C"
            )
            chiudi_btn.pack(side="right", padx=10, pady=5)  # type: ignore
            
        except Exception as e:
            logger.error(f"Errore aggiunta pulsante chiudi tab: {e}")
    
    def _apri_inventario_per_ricambi(self, callback: Callable[[Any], None]) -> None:
        """Metodo legacy - ora i ricambi sono caricati direttamente nella tab riparazione"""
        pass

    def _show_riparazioni_content(self):
        """Mostra il contenuto per le riparazioni"""
        # Pulisce il frame del contenuto
        if self.tab_content_frame:
            for widget in self.tab_content_frame.winfo_children():
                widget.destroy()

        # Titolo
        title_label = ctk.CTkLabel(
            self.tab_content_frame,
            text="🔧 Gestione Riparazioni",
            font=ctk.CTkFont(size=24, weight="bold")
        )
        title_label.pack(pady=20)  # type: ignore

        # Sottotitolo
        subtitle_label = ctk.CTkLabel(
            self.tab_content_frame,
            text="Seleziona il tipo di riparazione da eseguire",
            font=ctk.CTkFont(size=16)
        )
        subtitle_label.pack(pady=(0, 30))  # type: ignore

        # Frame per il contenuto
        content_frame = ctk.CTkFrame(
            self.tab_content_frame, fg_color="transparent")
        content_frame.pack(fill="both", expand=True, padx=20, pady=20)  # type: ignore

        # Frame per la selezione tipo cliente
        tipo_frame = ctk.CTkFrame(content_frame)
        tipo_frame.pack(fill="x", pady=(0, 20))  # type: ignore

        # Titolo selezione tipo
        tipo_title = ctk.CTkLabel(
            tipo_frame,
            text="👤 Tipo di Cliente",
            font=ctk.CTkFont(size=16, weight="bold")
        )
        tipo_title.pack(pady=15, padx=15, anchor="w")  # type: ignore

        # Pulsanti per tipo cliente
        cliente_buttons_frame = ctk.CTkFrame(tipo_frame, fg_color="transparent")
        cliente_buttons_frame.pack(fill="x", padx=15, pady=(0, 15))  # type: ignore

        # Pulsante Cliente Esterno
        cliente_btn = ctk.CTkButton(
            cliente_buttons_frame,
            text="👥 CLIENTE ESTERNO\n\nRiparazione per cliente esterno\n(Prezzo: Mano d'opera + Ricambi)",
            command=lambda: self._seleziona_operazioni_cliente("esterno"),
            width=250,
            height=120,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#059669",
            hover_color="#047857"
        )
        cliente_btn.pack(side="left", padx=10, fill="both", expand=True)  # type: ignore

        # Pulsante Officina Interna
        officina_btn = ctk.CTkButton(
            cliente_buttons_frame,
            text="🏭 OFFICINA INTERNA\n\nRiparazione per officina interna\n(Prezzo: Ricambi × 2 + Aggiustamento)",
            command=lambda: self._seleziona_operazioni_cliente("interna"),
            width=250,
            height=120,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#DC2626",
            hover_color="#B91C1C"
        )
        officina_btn.pack(side="left", padx=10, fill="both", expand=True)  # type: ignore

        # Pulsanti di controllo
        button_frame = ctk.CTkFrame(
            self.tab_content_frame, fg_color="transparent")
        button_frame.pack(pady=20)  # type: ignore

        # Pulsante Torna alla selezione
        back_btn = ctk.CTkButton(
            button_frame,
            text="⬅️ Torna alla Selezione",
            command=self._nuovo_lavoro_tab_content,
            width=200,
            height=40,
            font=ctk.CTkFont(size=14),
            fg_color="#6B7280",
            hover_color="#4B5563"
        )
        back_btn.pack(side="left", padx=10)  # type: ignore

        # Pulsante Chiudi tab
        close_btn = ctk.CTkButton(
            button_frame,
            text="❌ Chiudi Tab",
            command=lambda: self.tab_manager.close_tab("nuovo_lavoro"),  # type: ignore
            width=200,
            height=40,
            font=ctk.CTkFont(size=14),
            fg_color="#DC2626",
            hover_color="#B91C1C"
        )
        close_btn.pack(side="left", padx=10)  # type: ignore

    def _seleziona_operazioni_cliente(self, tipo_cliente: str) -> None:
        """Seleziona le operazioni in base al tipo di cliente"""
        try:
            # Pulisce il frame del contenuto
            if self.tab_content_frame:
                for widget in self.tab_content_frame.winfo_children():
                    widget.destroy()

            # Titolo
            tipo_text = "Cliente Esterno" if tipo_cliente == "esterno" else "Officina Interna"
            title_label = ctk.CTkLabel(
                self.tab_content_frame,
                text=f"🔧 Operazioni per {tipo_text}",
                font=ctk.CTkFont(size=24, weight="bold")
            )
            title_label.pack(pady=20)  # type: ignore

            # Sottotitolo
            subtitle_label = ctk.CTkLabel(
                self.tab_content_frame,
                text="Seleziona le operazioni da eseguire",
                font=ctk.CTkFont(size=16)
            )
            subtitle_label.pack(pady=(0, 30))  # type: ignore

            # Frame per il contenuto
            content_frame = ctk.CTkFrame(
                self.tab_content_frame, fg_color="transparent")
            content_frame.pack(fill="both", expand=True, padx=20, pady=20)  # type: ignore

            # Carica le operazioni dal database
            self._carica_operazioni_riparazioni(content_frame, tipo_cliente)

        except Exception as e:
            logger.error(f"Errore selezione operazioni cliente: {e}")
            messagebox.showerror("Errore", f"Errore nella selezione operazioni: {e}")

    def _carica_operazioni_riparazioni(self, parent_frame: Any, tipo_cliente: str) -> None:
        """Carica le operazioni di riparazione dal database"""
        try:
            if not hasattr(self, 'officina_controller') or not self.officina_controller:
                # Messaggio se controller non disponibile
                no_controller_label = ctk.CTkLabel(
                    parent_frame,
                    text="⚠️ Controller officina non disponibile\n\nConfigura le operazioni nelle Impostazioni → Listino",
                    font=ctk.CTkFont(size=14),
                    text_color="#DC2626"
                )
                no_controller_label.pack(pady=50)  # type: ignore
                return

            # Ottieni categorie e operazioni
            categorie = self.officina_controller.get_categorie_operazioni()
            operazioni = self.officina_controller.get_operazioni()

            if not categorie and not operazioni:
                # Messaggio se non ci sono operazioni
                no_ops_label = ctk.CTkLabel(
                    parent_frame,
                    text="📝 Nessuna operazione configurata\n\nVai in Impostazioni → Listino per aggiungere operazioni",
                    font=ctk.CTkFont(size=14),
                    text_color="#6B7280"
                )
                no_ops_label.pack(pady=50)  # type: ignore
                return

            # Frame scrollabile per le operazioni
            scroll_frame = ctk.CTkScrollableFrame(parent_frame, height=400)
            scroll_frame.pack(fill="both", expand=True, padx=10, pady=10)  # type: ignore

            # Raggruppa operazioni per categoria
            operazioni_per_categoria = {}
            for operazione in operazioni:
                cat_id = operazione['categoria_id']
                if cat_id not in operazioni_per_categoria:
                    operazioni_per_categoria[cat_id] = []
                operazioni_per_categoria[cat_id].append(operazione)  # type: ignore

            # Mostra operazioni per categoria
            for categoria in categorie:
                cat_id = categoria['id']
                if cat_id in operazioni_per_categoria:
                    # Titolo categoria
                    cat_label = ctk.CTkLabel(
                        scroll_frame,
                        text=f"📁 {categoria['nome']}",
                        font=ctk.CTkFont(size=16, weight="bold"),
                        text_color="#2B5A27"
                    )
                    cat_label.pack(pady=(10, 5), padx=10, anchor="w")  # type: ignore

                    # Frame per le operazioni della categoria
                    ops_frame = ctk.CTkFrame(scroll_frame, fg_color="transparent")
                    ops_frame.pack(fill="x", padx=20, pady=(0, 10))  # type: ignore

                    for operazione in operazioni_per_categoria[cat_id]:  # type: ignore
                        self._create_operazione_widget(ops_frame, operazione, tipo_cliente)  # type: ignore

        except Exception as e:
            logger.error(f"Errore caricamento operazioni riparazioni: {e}")
            messagebox.showerror("Errore", f"Errore nel caricamento operazioni: {e}")

    def _create_operazione_widget(self, parent_frame: Any, operazione: Dict[str, Any], tipo_cliente: str) -> None:  # type: ignore
        """Crea il widget per una singola operazione"""
        try:
            # Frame per l'operazione
            op_frame = ctk.CTkFrame(parent_frame)
            op_frame.pack(fill="x", pady=2, padx=5)  # type: ignore

            # Nome operazione
            nome_label = ctk.CTkLabel(
                op_frame,
                text=f"⚙️ {operazione['nome']}",
                font=ctk.CTkFont(size=12, weight="bold")
            )
            nome_label.pack(side="left", padx=10, pady=8)  # type: ignore

            # Prezzo (placeholder per ora)
            prezzo_text = "€ --"  # TODO: Calcola prezzo in base al tipo cliente
            prezzo_label = ctk.CTkLabel(
                op_frame,
                text=prezzo_text,
                font=ctk.CTkFont(size=12),
                text_color="#059669"
            )
            prezzo_label.pack(side="right", padx=10, pady=8)  # type: ignore

            # Pulsante seleziona
            select_btn = ctk.CTkButton(
                op_frame,
                text="✅ Seleziona",
                command=lambda: self._seleziona_operazione(operazione, tipo_cliente),
                width=100,
                height=30,
                font=ctk.CTkFont(size=10)
            )
            select_btn.pack(side="right", padx=5, pady=8)  # type: ignore

        except Exception as e:
            logger.error(f"Errore creazione widget operazione: {e}")

    def _seleziona_operazione(self, operazione: Dict[str, Any], tipo_cliente: str) -> None:
        """Seleziona un'operazione specifica"""
        try:
            tipo_text = "Cliente Esterno" if tipo_cliente == "esterno" else "Officina Interna"
            messagebox.showinfo(
                "Operazione Selezionata",
                f"Operazione: {operazione['nome']}\n"
                f"Tipo: {tipo_text}\n\n"
                f"Funzionalità di creazione lavoro in sviluppo..."
            )
        except Exception as e:
            logger.error(f"Errore selezione operazione: {e}")

    def _inventario_tab_content(self) -> None:
        """Contenuto della tab inventario"""
        if not self.tab_content_frame:
            return
        # Pulisce il frame del contenuto
        if self.tab_content_frame:
            for widget in self.tab_content_frame.winfo_children():
                widget.destroy()  # type: ignore

        # Frame principale - RESPONSIVE
        main_frame = ctk.CTkFrame(
            self.tab_content_frame, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=5, pady=5)  # type: ignore

        # Inizializza la GUI inventario se non esiste
        if not hasattr(self, 'inventario_gui') or self.inventario_gui is None:
            from src.gui.inventario_gui import InventarioGUI
            self.inventario_gui = InventarioGUI(self, getattr(self, "guida_manager", None))
        
        # Mostra il contenuto dell'inventario
        if self.inventario_gui is not None:
            self.inventario_gui.mostra_inventario_content(main_frame)
        else:
            messagebox.showerror("Errore", "Impossibile inizializzare la GUI inventario.")

    def run(self):
        """Avvia l'applicazione"""
        global _app_instance_active
        if getattr(self, "_mainloop_started", False):
            logger.warning("mainloop già in esecuzione, run ignorato")
            return

        self._mainloop_started = True
        try:
            try:
                log_step("6 BEFORE_DEICONIFY")
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
                self.root.update_idletasks()
                _force_show_window(self.root)
                log_step("7 AFTER_DEICONIFY")
                self._log_startup_ready()
                self.root.after(50, self._schedule_dashboard_first_layout_settle)
                self.root.after(450, self._start_auto_optimizer)

                def _ensure_visible() -> None:
                    try:
                        if not bool(self.root.winfo_viewable()):
                            log_step("FORCE_VISIBLE: root not viewable -> deiconify/lift")
                            self.root.deiconify()
                            self.root.lift()
                            self.root.focus_force()
                            self.root.update_idletasks()
                            _force_show_window(self.root)
                    except Exception as ensure_error:
                        log_step(f"FORCE_VISIBLE_ERROR: {ensure_error}")

                self.root.after(1000, _ensure_visible)
            except Exception as schedule_error:
                logger.error(f"Errore scheduling show in run(): {schedule_error}")
                log_step(f"DEICONIFY_OR_SCHEDULE_ERROR: {schedule_error}")
            log_step("8 BEFORE_MAINLOOP")
            self.root.mainloop()
            log_step("9 AFTER_MAINLOOP")
        except Exception as run_error:
            logger.critical(f"Errore durante mainloop: {run_error}", "MAINLOOP", run_error)
            log_step(f"MAINLOOP_ERROR: {run_error}")
            raise
        finally:
            self._mainloop_started = False
            _app_instance_active = False

    def _ensure_window_visible(self) -> None:
        """Forza la finestra principale in stato visibile/normal."""
        try:
            _force_show_window(self.root)
        except Exception as e:
            logger.error(f"Impossibile forzare visibilità finestra: {e}")

def main():
    """Funzione principale"""
    try:
        startup_main_t0 = perf_counter_start()
        _install_global_crash_hooks()
        log_step("MAIN_ENTRY")
        print("[INIT] Avvio Gestionale Biciclette v1.0...")
        app = GestionaleApp()
        log_step("MAIN_APP_CREATED")
        log_perf_elapsed("startup_main_app_init", startup_main_t0, stage="after_app_init")
        print("[OK] Applicazione inizializzata, avvio GUI...")
        log_step("MAIN_BEFORE_RUN")
        app.run()
        log_step("MAIN_AFTER_RUN")
    except KeyboardInterrupt:
        # Uscita manuale da console/IDE: non trattarla come crash.
        try:
            logger.info("Avvio interrotto manualmente dall'utente", "MAIN")
        except Exception:
            pass
        log_step("MAIN_INTERRUPTED")
        print("[INTERRUPTED] Avvio interrotto manualmente.")
        return
    except (ImportError, AttributeError, RuntimeError) as e:
        error_msg = f"Errore nell'avvio dell'applicazione:\n{str(e)}"
        print(f"[ERR] {error_msg}")
        logger.critical(error_msg, "MAIN", e)
        log_step(f"MAIN_FATAL_ERROR: {e}")
        try:
            messagebox.showerror("Errore Critico", error_msg)
        except Exception:
            pass
        sys.exit(1)
    except Exception as e:  # pylint: disable=broad-except
        error_msg = f"Errore imprevisto nell'avvio dell'applicazione:\n{str(e)}"
        print(f"[ERR] {error_msg}")
        import traceback
        traceback.print_exc()
        logger.critical(error_msg, "MAIN", e)
        log_step(f"MAIN_UNEXPECTED_ERROR: {e}")
        try:
            messagebox.showerror("Errore Critico", error_msg)
        except Exception:
            pass
        sys.exit(1)
    finally:
        logger.log_application_stop()


if __name__ == "__main__":
    main()
