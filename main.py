from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.scrollview import ScrollView
from kivy.graphics import Color, RoundedRectangle, Rectangle, Line
from kivy.properties import ListProperty, NumericProperty
from kivy.uix.widget import Widget
from kivy.uix.behaviors import ButtonBehavior
from kivy.metrics import dp
import sqlite3
import os
import shutil
import hashlib
from datetime import datetime
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.core.window import Window
from kivy.utils import platform

DB_PATH = "journal.db"
PHOTOS_DIR = "photos"


if platform == 'android':
    # request permissions after showing a friendly explanation popup
    from android.permissions import request_permissions, Permission
    from kivy.clock import Clock

    def _request_permissions_now():
        """
        Call Android runtime permission request.
        Kept in a separate function so UI can ask first.
        """
        try:
            request_permissions([
                Permission.WRITE_EXTERNAL_STORAGE,
                Permission.READ_EXTERNAL_STORAGE,
                Permission.CAMERA
            ])
        except Exception:
            # Best-effort: older/newer Android variations may raise; ignore here
            pass

    def show_permission_prompt():
        """
        Show a popup explaining why we need permissions, then call request_permissions
        only if the user taps 'Allow'.
        """
        content = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(12))
        # short explanatory text
        msg = Label(
            text="Day One's Journey needs access to your camera and storage so you can take and attach photos to journal entries.",
            halign="left",
            valign="middle"
        )
        msg.text_size = (Window.width * 0.8, None)
        msg.size_hint_y = None
        msg.height = dp(80)
        content.add_widget(msg)

        btn_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(12))
        allow_btn = Button(text="Allow", size_hint_x=0.5)
        deny_btn = Button(text="Don't Allow", size_hint_x=0.5)
        btn_row.add_widget(allow_btn)
        btn_row.add_widget(deny_btn)
        content.add_widget(btn_row)

        popup = Popup(title="Permissions required",
                      content=content,
                      size_hint=(0.9, 0.35),
                      auto_dismiss=False)

        def _on_allow(*_):
            # request runtime permissions
            _request_permissions_now()
            popup.dismiss()

        def _on_deny(*_):
            # simply dismiss; app will continue but photo features may fail
            popup.dismiss()

        allow_btn.bind(on_release=_on_allow)
        deny_btn.bind(on_release=_on_deny)

        # schedule to open on next frame (avoid opening during module import)
        Clock.schedule_once(lambda dt: popup.open(), 0.1)

    # show the prompt at startup
    show_permission_prompt()

else:

    Window.size = (360, 640)


def make_colored_button(text, bg_rgba, width=150, height=44):
    """Create a styled button with rounded corners"""
    b = Button(text=text,
               size_hint=(None, None),
               size=(width, height),
               background_normal="",
               background_color=(0, 0, 0, 0))
    with b.canvas.before:
        Color(*bg_rgba)
        b._rect = RoundedRectangle(pos=b.pos, size=b.size, radius=[12])
        Color(0, 0, 0, 0.08)
        b._border = Line(rounded_rectangle=[b.x, b.y, b.width, b.height, 12], width=1)

    def update_rect(instance, *a):
        b._rect.pos = b.pos
        b._rect.size = b.size
        try:
            b._border.rounded_rectangle = [b.x, b.y, b.width, b.height, 12]
        except Exception:
            b._border.rectangle = (b.x, b.y, b.width, b.height)

    b.bind(pos=update_rect, size=update_rect)
    return b


def hash_password(password: str) -> str:
    """Hash password using SHA256"""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password: str, hashed: str) -> bool:
    """Verify password against hash"""
    return hash_password(password) == hashed


class SelectableLabel(ButtonBehavior, Label):
    """Clickable label for table rows"""

    def __init__(self, entry_id=None, select_callback=None, **kwargs):
        super().__init__(**kwargs)
        self.entry_id = entry_id
        self.select_callback = select_callback

    def on_release(self):
        if callable(self.select_callback):
            self.select_callback(self.entry_id)


class PhotoThumb(ButtonBehavior, BoxLayout):
    """Photo thumbnail widget"""

    def __init__(self, image_path=None, preview_callback=None, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.size_hint_y = None
        self.height = dp(100)
        self.image_path = image_path
        self.preview_callback = preview_callback

        with self.canvas.before:
            Color(1, 1, 1, 1)
            self.bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[10])
            Color(0.85, 0.85, 0.85, 1)
            self.border = Line(rounded_rectangle=[self.x, self.y, self.width, self.height, 10], width=1)

        self.bind(pos=self._update, size=self._update)

        if self.image_path and os.path.exists(self.image_path):
            img = Image(source=self.image_path, allow_stretch=True, keep_ratio=True)
            self.add_widget(img)
        else:
            lbl = Label(text="No Photo", color=(0.45, 0.45, 0.45, 1))
            self.add_widget(lbl)

    def on_release(self):
        if self.image_path and os.path.exists(self.image_path) and callable(self.preview_callback):
            self.preview_callback(self.image_path)

    def _update(self, *a):
        self.bg.pos = self.pos
        self.bg.size = self.size
        try:
            self.border.rounded_rectangle = [self.x, self.y, self.width, self.height, 10]
        except Exception:
            self.border.rectangle = (self.x, self.y, self.width, self.height)


class RoundedCard(BoxLayout):
    """Rounded card container"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.padding = 12
        self.spacing = 8
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self.bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[16])
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *a):
        self.bg.pos = self.pos
        self.bg.size = self.size


class DatePickerPopup(Popup):
    """Date picker popup dialog"""

    def __init__(self, initial_date=None, on_select=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "Pick Date (MM/DD/YYYY)"
        self.size_hint = (0.85, 0.5)  # Larger for mobile
        self.auto_dismiss = False
        self.on_select = on_select

        box = BoxLayout(orientation="vertical", spacing=12, padding=16)
        row = BoxLayout(size_hint_y=None, height=50, spacing=8)

        self.mm = TextInput(text="", multiline=False, hint_text="MM", input_filter="int", font_size=18)
        self.dd = TextInput(text="", multiline=False, hint_text="DD", input_filter="int", font_size=18)
        self.yyyy = TextInput(text="", multiline=False, hint_text="YYYY", input_filter="int", font_size=18)

        row.add_widget(self.mm)
        row.add_widget(self.dd)
        row.add_widget(self.yyyy)
        box.add_widget(row)

        if initial_date:
            try:
                dt = datetime.strptime(initial_date, "%m/%d/%Y")
                self.mm.text = f"{dt.month:02d}"
                self.dd.text = f"{dt.day:02d}"
                self.yyyy.text = f"{dt.year}"
            except Exception:
                pass

        btn_row = BoxLayout(size_hint_y=None, height=50, spacing=8)
        today_btn = Button(text="Today", font_size=16)
        ok_btn = Button(text="OK", font_size=16)
        cancel_btn = Button(text="Cancel", font_size=16)

        btn_row.add_widget(today_btn)
        btn_row.add_widget(ok_btn)
        btn_row.add_widget(cancel_btn)
        box.add_widget(btn_row)

        today_btn.bind(on_release=self._fill_today)
        ok_btn.bind(on_release=self._ok)
        cancel_btn.bind(on_release=lambda *_: self.dismiss())

        self.content = box

    def _fill_today(self, *_):
        t = datetime.now()
        self.mm.text = f"{t.month:02d}"
        self.dd.text = f"{t.day:02d}"
        self.yyyy.text = f"{t.year}"

    def _ok(self, *_):
        try:
            mm = int(self.mm.text)
            dd = int(self.dd.text)
            yyyy = int(self.yyyy.text)
            dt = datetime(yyyy, mm, dd)  # validate
            s = dt.strftime("%m/%d/%Y")
            if callable(self.on_select):
                self.on_select(s)
            self.dismiss()
        except Exception:
            Popup(title="Invalid date",
                  content=Label(text="Please enter a valid date."),
                  size_hint=(0.7, 0.4)).open()


class LoginScreen(Screen):
    """Login screen"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        with self.canvas.before:
            Color(0.18, 0.45, 0.95, 1)
            self.bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._upd, size=self._upd)

        card = BoxLayout(
            orientation="vertical",
            size_hint=(0.9, None),
            height=dp(420),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            padding=dp(20),
            spacing=dp(15)
        )

        with card.canvas.before:
            Color(1, 1, 1, 1)
            self.card_bg = RoundedRectangle(pos=card.pos, size=card.size, radius=[20])
            Color(0, 0, 0, 0.08)
            self.card_border = Line(rounded_rectangle=[card.x, card.y, card.width, card.height, 20], width=1)

        card.bind(pos=self._update_card, size=self._update_card)

        card.add_widget(Label(
            text="[b]DAY ONE'S JOURNEY[/b]",
            markup=True,
            font_size=dp(28),
            color=(0.18, 0.45, 0.95, 1),
            size_hint_y=None,
            height=dp(60)
        ))

        self.username = TextInput(
            hint_text="Username",
            multiline=False,
            size_hint_y=None,
            height=dp(50),
            padding=[dp(10), dp(10), dp(10), dp(10)],
            background_color=(0.95, 0.95, 0.95, 1),
            foreground_color=(0, 0, 0, 1),
            cursor_color=(0.18, 0.45, 0.95, 1),
            font_size=dp(16)
        )

        self.password = TextInput(
            hint_text="Password",
            multiline=False,
            password=True,
            size_hint_y=None,
            height=dp(50),
            padding=[dp(10), dp(10), dp(10), dp(10)],
            background_color=(0.95, 0.95, 0.95, 1),
            foreground_color=(0, 0, 0, 1),
            cursor_color=(0.18, 0.45, 0.95, 1),
            font_size=dp(16)
        )

        card.add_widget(self.username)
        card.add_widget(self.password)

        win_width = Window.width if Window.width > 0 else 360

        login_btn = make_colored_button("Login", (0.18, 0.45, 0.95, 1),
                                        width=win_width * 0.8, height=dp(50))
        signup_btn = make_colored_button("Create Account", (0.6, 0.8, 1, 1),
                                         width=win_width * 0.8, height=dp(50))

        login_btn.bind(on_release=self.login)
        signup_btn.bind(on_release=lambda *_: setattr(App.get_running_app().sm, "current", "signup"))

        card.add_widget(login_btn)
        card.add_widget(signup_btn)

        self.add_widget(card)

    def _upd(self, *a):
        self.bg.pos = self.pos
        self.bg.size = self.size

    def _update_card(self, instance, *a):
        self.card_bg.pos = instance.pos
        self.card_bg.size = instance.size
        self.card_border.rounded_rectangle = [instance.x, instance.y, instance.width, instance.height, 20]

    def login(self, *_):
        app = App.get_running_app()
        c = app.db_conn.cursor()

        c.execute(
            "SELECT id, password FROM users WHERE username=?",
            (self.username.text.strip(),)
        )
        row = c.fetchone()

        if row and verify_password(self.password.text.strip(), row[1]):
            app.current_user_id = row[0]
            app.sm.current = "journal"
        else:
            Popup(title="Login Failed",
                  content=Label(text="Invalid credentials"),
                  size_hint=(0.7, 0.4)).open()


class SignupScreen(Screen):
    """Signup screen"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        with self.canvas.before:
            Color(0.18, 0.45, 0.95, 1)
            self.bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._upd, size=self._upd)

        card = BoxLayout(
            orientation="vertical",
            size_hint=(0.9, None),
            height=dp(420),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            padding=dp(20),
            spacing=dp(15)
        )

        with card.canvas.before:
            Color(1, 1, 1, 1)
            self.card_bg = RoundedRectangle(pos=card.pos, size=card.size, radius=[20])
            Color(0, 0, 0, 0.08)
            self.card_border = Line(rounded_rectangle=[card.x, card.y, card.width, card.height, 20], width=1)

        card.bind(pos=self._update_card, size=self._update_card)

        card.add_widget(Label(
            text="[b]Create Account[/b]",
            markup=True,
            font_size=dp(28),
            color=(0.18, 0.45, 0.95, 1),
            size_hint_y=None,
            height=dp(60)
        ))

        self.username = TextInput(
            hint_text="Username",
            multiline=False,
            size_hint_y=None,
            height=dp(50),
            padding=[dp(10), dp(10), dp(10), dp(10)],
            background_color=(0.95, 0.95, 0.95, 1),
            foreground_color=(0, 0, 0, 1),
            cursor_color=(0.18, 0.45, 0.95, 1),
            font_size=dp(16)
        )

        self.password = TextInput(
            hint_text="Password",
            multiline=False,
            password=True,
            size_hint_y=None,
            height=dp(50),
            padding=[dp(10), dp(10), dp(10), dp(10)],
            background_color=(0.95, 0.95, 0.95, 1),
            foreground_color=(0, 0, 0, 1),
            cursor_color=(0.18, 0.45, 0.95, 1),
            font_size=dp(16)
        )

        card.add_widget(self.username)
        card.add_widget(self.password)

        win_width = Window.width if Window.width > 0 else 360

        signup_btn = make_colored_button("Sign Up", (0.18, 0.45, 0.95, 1),
                                         width=win_width * 0.8, height=dp(50))
        back_btn = make_colored_button("Back", (0.6, 0.8, 1, 1),
                                       width=win_width * 0.8, height=dp(50))

        signup_btn.bind(on_release=self.create_account)
        back_btn.bind(on_release=lambda *_: setattr(App.get_running_app().sm, "current", "login"))

        card.add_widget(signup_btn)
        card.add_widget(back_btn)

        self.add_widget(card)

    def _upd(self, *a):
        self.bg.pos = self.pos
        self.bg.size = self.size

    def _update_card(self, instance, *a):
        self.card_bg.pos = instance.pos
        self.card_bg.size = instance.size
        self.card_border.rounded_rectangle = [instance.x, instance.y, instance.width, instance.height, 20]

    def create_account(self, *_):
        app = App.get_running_app()
        c = app.db_conn.cursor()

        username = self.username.text.strip()
        password = self.password.text.strip()

        if not username or not password:
            Popup(title="Error",
                  content=Label(text="Please enter both username and password."),
                  size_hint=(0.7, 0.4)).open()
            return

        try:
            c.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, hash_password(password))
            )
            app.db_conn.commit()
            Popup(title="Success",
                  content=Label(text="Account created!"),
                  size_hint=(0.7, 0.4)).open()
            app.sm.current = "login"
        except sqlite3.IntegrityError:
            Popup(title="Error",
                  content=Label(text="Username already exists."),
                  size_hint=(0.7, 0.4)).open()


class JournalApp(App):
    """Main journal application"""
    photo_paths = ListProperty([])
    selected_row_id = NumericProperty(0)

    def logout(self, *_):
        """Logout current user"""
        self.current_user_id = None
        self.sm.current = "login"

    def build_journal_ui(self):
        """Build the main journal interface"""
        root = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(12))

        with root.canvas.before:
            Color(0.18, 0.45, 0.95, 1)
            self.bg_rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._update_bg, size=self._update_bg)

        # Header
        header = BoxLayout(size_hint_y=None, height=dp(70), padding=dp(8))
        with header.canvas.before:
            Color(1, 0.88, 0.95, 1)
            header._bg = Rectangle(pos=header.pos, size=header.size)
        header.bind(pos=lambda *a: setattr(header._bg, "pos", header.pos),
                    size=lambda *a: setattr(header._bg, "size", header.size))

        header.add_widget(Label(
            text="[b]DAY ONE'S JOURNEY[/b]",
            markup=True,
            font_size=dp(22),
            color=(0.06, 0.06, 0.06, 1)
        ))

        logout_btn = make_colored_button("Logout", (1, 0.5, 0.5, 1), dp(100), dp(40))
        logout_btn.bind(on_release=self.logout)
        header.add_widget(logout_btn)

        root.add_widget(header)

        content_scroll = ScrollView(size_hint=(1, None), height=dp(380))
        content = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None, height=dp(550))
        content.bind(minimum_height=content.setter('height'))

        # Entry form card
        entry_card = RoundedCard(orientation="vertical", padding=dp(12), spacing=dp(8), size_hint_y=None,
                                 height=dp(280))

        entry_card.add_widget(Label(
            text="JOURNAL ENTRY",
            font_size=dp(18),
            color=(0, 0, 0, 1),
            size_hint_y=None,
            height=dp(30)
        ))

        self.nickname_input = TextInput(
            hint_text="Nickname",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            background_color=(0.97, 0.97, 0.97, 1),
            font_size=dp(14)
        )

        self.date_input = TextInput(
            hint_text="MM/DD/YYYY",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            background_color=(0.97, 0.97, 0.97, 1),
            font_size=dp(14)
        )

        pick_btn = make_colored_button("Pick Date", (0.75, 0.82, 1, 1), dp(110), dp(44))
        pick_btn.bind(on_release=self.open_date_picker)

        date_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        date_row.add_widget(self.date_input)
        date_row.add_widget(pick_btn)

        self.journal_input = TextInput(
            hint_text="Write your thoughts here...",
            multiline=True,
            size_hint_y=None,
            height=dp(120),
            background_color=(0.98, 0.98, 0.98, 1),
            font_size=dp(14)
        )

        entry_card.add_widget(self.nickname_input)
        entry_card.add_widget(date_row)
        entry_card.add_widget(self.journal_input)

        content.add_widget(entry_card)

        # Photo section
        photo_card = RoundedCard(orientation="vertical", size_hint_y=None, height=dp(260))
        photo_card.add_widget(Label(
            text="TODAY PHOTO",
            size_hint_y=None,
            height=dp(28),
            color=(0.06, 0.06, 0.06, 1),
            font_size=dp(16)
        ))

        self.today_holder = BoxLayout(size_hint_y=None, height=dp(120), padding=dp(10))
        with self.today_holder.canvas.before:
            Color(1, 1, 1, 0.95)
            self.today_bg_rect = RoundedRectangle(pos=self.today_holder.pos,
                                                  size=self.today_holder.size,
                                                  radius=[12])
        self.today_holder.bind(pos=self._upd_today_bg, size=self._upd_today_bg)
        photo_card.add_widget(self.today_holder)

        self.thumbs_grid = GridLayout(cols=3, spacing=dp(8), size_hint_y=None, padding=dp(6))
        self.thumbs_grid.bind(minimum_height=self.thumbs_grid.setter('height'))

        thumbs_scroll = ScrollView(size_hint=(1, None), size=(0, dp(60)))
        thumbs_scroll.add_widget(self.thumbs_grid)
        photo_card.add_widget(thumbs_scroll)

        upload_btn = make_colored_button("Upload Photo", (0.98, 0.76, 0.88, 1),
                                         width=dp(160), height=dp(40))
        upload_btn.bind(on_release=self.open_file_chooser)
        photo_card.add_widget(upload_btn)

        content.add_widget(photo_card)
        content_scroll.add_widget(content)
        root.add_widget(content_scroll)

        # Control buttons
        controls = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(6))

        add_btn = make_colored_button("Add", (0.90, 0.80, 1, 1), width=dp(80), height=dp(50))
        add_btn.bind(on_release=self.action_add)

        del_btn = make_colored_button("Delete", (1, 0.6, 0.6, 1), width=dp(80), height=dp(50))
        del_btn.bind(on_release=self.action_delete)

        view_btn = make_colored_button("View", (0.6, 1, 0.9, 1), width=dp(80), height=dp(50))
        view_btn.bind(on_release=self.action_view_all)

        clear_btn = make_colored_button("Clear", (0.6, 0.8, 1, 1), width=dp(80), height=dp(50))
        clear_btn.bind(on_release=self.action_clear)

        controls.add_widget(add_btn)
        controls.add_widget(del_btn)
        controls.add_widget(view_btn)
        controls.add_widget(clear_btn)

        root.add_widget(controls)

        # Table header
        header_grid = GridLayout(cols=4, size_hint_y=None, height=dp(36))
        titles = ["No.", "Nickname", "Date", "Photo"]
        for t in titles:
            lbl = Label(text=f"[b]{t}[/b]", markup=True, color=(1, 1, 1, 1), font_size=dp(13))
            header_grid.add_widget(lbl)
        root.add_widget(header_grid)

        # Table content
        self.table_grid = GridLayout(cols=4, size_hint_y=None, spacing=dp(4))
        self.table_grid.bind(minimum_height=self.table_grid.setter('height'))

        table_scroll = ScrollView(size_hint=(1, 0.18))
        table_scroll.add_widget(self.table_grid)
        root.add_widget(table_scroll)

        self.render_thumbs()
        self.load_table_rows()

        return root

    def build(self):
        """Build the app"""
        self.setup_db()
        self.current_user_id = None

        self.sm = ScreenManager()
        self.sm.add_widget(LoginScreen(name="login"))
        self.sm.add_widget(SignupScreen(name="signup"))

        journal = Screen(name="journal")
        journal.add_widget(self.build_journal_ui())
        self.sm.add_widget(journal)

        self.sm.current = "login"
        return self.sm

    def setup_db(self):
        """Initialize database"""
        self.db_conn = sqlite3.connect(DB_PATH)
        c = self.db_conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS journal_entries(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                nickname TEXT,
                date TEXT,
                journal_text TEXT,
                photo_paths TEXT DEFAULT '',
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

        c.execute(
            "INSERT OR IGNORE INTO users (username, password) VALUES (?, ?)",
            ("Mari", hash_password("012025"))
        )
        self.db_conn.commit()

    def clear_inputs(self):
        """Clear all input fields"""
        self.nickname_input.text = ""
        self.date_input.text = ""
        self.journal_input.text = ""
        self.photo_paths = []
        self.render_thumbs()
        self.selected_row_id = 0

    def action_clear(self, instance):
        """Clear inputs action"""
        self.clear_inputs()
        Popup(title="Cleared",
              content=Label(text="Inputs cleared."),
              size_hint=(0.6, 0.3)).open()

    def action_delete(self, instance):
        """Delete selected entry"""
        if not self.selected_row_id:
            Popup(
                title="Info",
                content=Label(text="Select a row to delete."),
                size_hint=(0.7, 0.4)
            ).open()
            return

        c = self.db_conn.cursor()
        c.execute("DELETE FROM journal_entries WHERE id = ?", (self.selected_row_id,))
        self.db_conn.commit()

        Popup(
            title="Success",
            content=Label(text=f"Deleted entry {self.selected_row_id}."),
            size_hint=(0.7, 0.4)
        ).open()

        self.clear_inputs()
        self.load_table_rows()

    def _update_bg(self, instance, *a):
        """Update background rectangle"""
        try:
            self.bg_rect.pos = instance.pos
            self.bg_rect.size = instance.size
        except Exception:
            pass

    def _upd_today_bg(self, *a):
        """Update today photo background"""
        try:
            self.today_bg_rect.pos = self.today_holder.pos
            self.today_bg_rect.size = self.today_holder.size
        except Exception:
            pass

    def open_date_picker(self, *_):
        """Open date picker dialog"""

        def on_date_selected(s):
            self.date_input.text = s

        dp = DatePickerPopup(initial_date=self.date_input.text, on_select=on_date_selected)
        dp.open()

    def open_file_chooser(self, instance):
        """Open file chooser for photos"""
        # Use plyer.filechooser on Android (native picker) — more reliable under scoped storage
        if platform == 'android':
            try:
                # lazy import plyer to avoid failing on desktop or missing package
                from plyer import filechooser
                # opens native picker; callback receives a list of selected file paths
                filechooser.open_file(on_selection=self._on_filechooser_selection, multiple=True, mime_type="image/*")
                return
            except Exception as e:
                # If plyer isn't available or fails, fall back to the older Intent approach (best-effort)
                print(f"plyer.filechooser failed: {e}. Falling back to Intent picker.")
                try:
                    from android import activity
                    from jnius import autoclass
                    Intent = autoclass('android.content.Intent')
                    PythonActivity = autoclass('org.kivy.android.PythonActivity')
                    intent = Intent(Intent.ACTION_PICK)
                    intent.setType("image/*")
                    PythonActivity.mActivity.startActivityForResult(intent, 1)
                    # Note: this older fallback won't be handled here; prefer using plyer.
                    return
                except Exception as e2:
                    print("Fallback Intent also failed:", e2)
                    Popup(title="Error",
                          content=Label(text="Unable to open file chooser on this device."),
                          size_hint=(0.7, 0.3)).open()
                    return

        # Desktop file chooser (unchanged)
        chooser = FileChooserIconView(filters=["*.png", "*.jpg", "*.jpeg"])
        chooser.path = os.path.expanduser("~")
        chooser.multiselect = True

        box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(10))
        box.add_widget(chooser)

        btn_row = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        select_btn = Button(text="Select Photo(s)", font_size=dp(16))
        cancel_btn = Button(text="Cancel", font_size=dp(16))

        btn_row.add_widget(select_btn)
        btn_row.add_widget(cancel_btn)
        box.add_widget(btn_row)

        popup = Popup(title="Choose Photos", content=box, size_hint=(0.9, 0.9))

        def finalize_selection(*_):
            selection = chooser.selection
            if not selection:
                popup.dismiss()
                return

            os.makedirs(PHOTOS_DIR, exist_ok=True)

            for p in selection:
                if os.path.exists(p):
                    filename = os.path.basename(p)
                    dest = os.path.join(PHOTOS_DIR, filename)

                    if os.path.exists(dest):
                        base, ext = os.path.splitext(filename)
                        dest = os.path.join(PHOTOS_DIR, f"{base}_{int(datetime.now().timestamp())}{ext}")

                    try:
                        shutil.copy(p, dest)
                        if dest not in self.photo_paths:
                            self.photo_paths.append(dest)
                    except Exception:
                        pass

            self.render_thumbs()
            popup.dismiss()

        select_btn.bind(on_release=finalize_selection)
        cancel_btn.bind(on_release=lambda *_: popup.dismiss())
        popup.open()

    def _on_filechooser_selection(self, selection):
        """
        Callback used by plyer.filechooser.open_file on Android.
        selection: list of file paths (strings) returned by the native picker.
        """
        try:
            if not selection:
                print("No files selected by native picker.")
                return

            os.makedirs(PHOTOS_DIR, exist_ok=True)

            for p in selection:
                if not p:
                    continue
                # plyer usually returns absolute filesystem paths. If path exists, copy to PHOTOS_DIR.
                if os.path.exists(p):
                    filename = os.path.basename(p)
                    dest = os.path.join(PHOTOS_DIR, filename)
                    if os.path.exists(dest):
                        base, ext = os.path.splitext(filename)
                        dest = os.path.join(PHOTOS_DIR, f"{base}_{int(datetime.now().timestamp())}{ext}")
                    try:
                        shutil.copy(p, dest)
                        if dest not in self.photo_paths:
                            self.photo_paths.append(dest)
                    except Exception as e:
                        print(f"Failed copying {p} -> {dest}: {e}")
                else:
                    # If the returned path doesn't exist (for example some devices may return a content:// URI),
                    # we'll log and skip it for now. We can add a content-resolver copy if you see content:// URIs.
                    print(f"Selected path does not exist on filesystem: {p}")
            # Refresh thumbnails
            self.render_thumbs()
        except Exception as e:
            print(f"_on_filechooser_selection error: {e}")

    def render_thumbs(self):
        """Render photo thumbnails"""
        self.thumbs_grid.clear_widgets()

        for p in self.photo_paths[:12]:
            thumb = PhotoThumb(image_path=p, preview_callback=self._open_preview_and_set_today)
            self.thumbs_grid.add_widget(thumb)

        placeholders = max(0, 6 - len(self.photo_paths))
        for _ in range(placeholders):
            ph = Widget(size_hint_y=None, height=dp(100))
            with ph.canvas:
                Color(1, 1, 1, 0.25)
                ph._bg = RoundedRectangle(pos=ph.pos, size=ph.size, radius=[10])
                Color(1, 1, 1, 0.35)
                ph._border = Line(rounded_rectangle=[ph.x, ph.y, ph.width, ph.height, 10], width=1)

            def upd_ph(inst, *a):
                inst._bg.pos = inst.pos
                inst._bg.size = inst.size
                try:
                    inst._border.rounded_rectangle = [inst.x, inst.y, inst.width, inst.height, 10]
                except:
                    inst._border.rectangle = (inst.x, inst.y, inst.width, inst.height)

            ph.bind(pos=upd_ph, size=upd_ph)
            self.thumbs_grid.add_widget(ph)

        self._update_today_photo()

    def _update_today_photo(self):
        """Update the main today photo display"""
        for ch in list(self.today_holder.children):
            try:
                self.today_holder.remove_widget(ch)
            except Exception:
                pass

        if self.photo_paths:
            first = self.photo_paths[0]
            img = Image(source=first, allow_stretch=True, keep_ratio=True)
            self.today_holder.add_widget(img)

    def _open_preview_and_set_today(self, image_path):
        """Open image preview with option to set as today"""
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        img = Image(source=image_path, allow_stretch=True, keep_ratio=True)
        box.add_widget(img)

        btn_row = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        set_btn = Button(text="Set as Today", font_size=dp(16))
        close_btn = Button(text="Close", font_size=dp(16))

        btn_row.add_widget(set_btn)
        btn_row.add_widget(close_btn)
        box.add_widget(btn_row)

        pop = Popup(title="Preview", content=box, size_hint=(0.9, 0.9))

        def _set_today(*a):
            try:
                if image_path in self.photo_paths:
                    self.photo_paths.remove(image_path)
                self.photo_paths.insert(0, image_path)
                self.render_thumbs()
            except Exception:
                pass
            pop.dismiss()

        set_btn.bind(on_release=_set_today)
        close_btn.bind(on_release=lambda *_: pop.dismiss())
        pop.open()

    def open_view_popup(self, entry_id):
        """Open view popup for an entry"""
        c = self.db_conn.cursor()
        c.execute(
            "SELECT nickname, date, journal_text, photo_paths "
            "FROM journal_entries WHERE id=? AND user_id=?",
            (entry_id, self.current_user_id)
        )
        row = c.fetchone()
        if not row:
            return

        nickname, date, journal_text, photo_paths = row
        photos = photo_paths.split("|") if photo_paths else []

        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))

        with root.canvas.before:
            Color(1, 1, 1, 1)
            card_bg = RoundedRectangle(radius=[22])

        root.bind(
            pos=lambda *_: setattr(card_bg, "pos", root.pos),
            size=lambda *_: setattr(card_bg, "size", root.size)
        )

        header = BoxLayout(size_hint_y=None, height=dp(56))
        with header.canvas.before:
            Color(0.82, 0.74, 1, 1)
            hbg = RoundedRectangle(radius=[18])

        header.bind(
            pos=lambda *_: setattr(hbg, "pos", header.pos),
            size=lambda *_: setattr(hbg, "size", header.size)
        )

        header.add_widget(Label(
            text="Journal Memory",
            font_size=dp(18),
            color=(1, 1, 1, 1)
        ))

        root.add_widget(header)

        meta = Label(
            text=f"[b]{nickname}[/b]  •  {date}",
            markup=True,
            font_size=dp(14),
            color=(0.45, 0.45, 0.55, 1),
            size_hint_y=None,
            height=dp(28)
        )
        root.add_widget(meta)

        image_holder = BoxLayout(size_hint_y=None, height=dp(220))
        with image_holder.canvas.before:
            Color(0.97, 0.97, 0.99, 1)
            img_bg = RoundedRectangle(radius=[16])

        image_holder.bind(
            pos=lambda *_: setattr(img_bg, "pos", image_holder.pos),
            size=lambda *_: setattr(img_bg, "size", image_holder.size)
        )

        if photos and os.path.exists(photos[0]):
            image_holder.add_widget(
                Image(source=photos[0], allow_stretch=True, keep_ratio=True)
            )
        else:
            image_holder.add_widget(Label(
                text="No photo for today",
                color=(0.6, 0.6, 0.7, 1)
            ))

        root.add_widget(image_holder)

        journal_box = BoxLayout(size_hint_y=None, height=dp(200))
        with journal_box.canvas.before:
            Color(0.99, 0.99, 0.99, 1)
            jbg = RoundedRectangle(radius=[16])

        journal_box.bind(
            pos=lambda *_: setattr(jbg, "pos", journal_box.pos),
            size=lambda *_: setattr(jbg, "size", journal_box.size)
        )

        journal_view = TextInput(
            text=journal_text,
            readonly=True,
            background_color=(0, 0, 0, 0),
            foreground_color=(0.35, 0.35, 0.45, 1),
            cursor_color=(0.8, 0.6, 1, 1),
            padding=[dp(12), dp(12)],
            font_size=dp(14)
        )

        journal_box.add_widget(journal_view)
        root.add_widget(journal_box)

        close_btn = make_colored_button(
            "Close",
            (1, 0.78, 0.88, 1),
            width=dp(140),
            height=dp(44)
        )

        popup = Popup(
            title="",
            content=root,
            size_hint=(0.95, 0.9),
            auto_dismiss=False,
            background=""
        )

        close_btn.bind(on_release=lambda *_: popup.dismiss())
        root.add_widget(close_btn)

        popup.open()

    def action_add(self, instance):
        """Add new journal entry"""
        nickname = (self.nickname_input.text or "").strip()
        date = (self.date_input.text or "").strip()
        journal_text = (self.journal_input.text or "").strip()
        photos = "|".join(self.photo_paths)

        if not nickname or not date or not journal_text:
            Popup(title="Info",
                  content=Label(text="Please fill Nickname, Date, and Journal."),
                  size_hint=(0.7, 0.4)).open()
            return

        c = self.db_conn.cursor()
        c.execute(
            "INSERT INTO journal_entries (user_id, nickname, date, journal_text, photo_paths) "
            "VALUES (?, ?, ?, ?, ?)",
            (self.current_user_id, nickname, date, journal_text, photos)
        )
        self.db_conn.commit()

        Popup(title="Success",
              content=Label(text="Entry added."),
              size_hint=(0.7, 0.4)).open()

        self.clear_inputs()
        self.load_table_rows()

    def action_view_all(self, instance):
        """View selected entry"""
        if not self.selected_row_id:
            Popup(
                title="Info",
                content=Label(text="Select an entry to view."),
                size_hint=(0.7, 0.4)
            ).open()
            return

        self.open_view_popup(self.selected_row_id)

    def load_table_rows(self):
        """Load all journal entries into table"""
        self.table_grid.clear_widgets()
        c = self.db_conn.cursor()
        c.execute(
            "SELECT id, nickname, date, journal_text, photo_paths "
            "FROM journal_entries WHERE user_id=? ORDER BY id ASC",
            (self.current_user_id,)
        )
        rows = c.fetchall()

        for display_index, r in enumerate(rows, start=1):
            entry_id, nick, date, journal_text, photo_paths = r

            photo_list = photo_paths.split("|") if photo_paths else []
            has_photo = len(photo_list) > 0 and photo_list[0] != ""

            id_lbl = SelectableLabel(
                text=str(display_index),
                color=(1, 1, 1, 1),
                size_hint_y=None,
                height=dp(36),
                font_size=dp(13),
                entry_id=entry_id,
                select_callback=self.select_row
            )

            nick_lbl = SelectableLabel(
                text=nick,
                color=(1, 1, 1, 1),
                size_hint_y=None,
                height=dp(36),
                font_size=dp(13),
                entry_id=entry_id,
                select_callback=self.select_row
            )

            date_lbl = SelectableLabel(
                text=date,
                color=(1, 1, 1, 1),
                size_hint_y=None,
                height=dp(36),
                font_size=dp(13),
                entry_id=entry_id,
                select_callback=self.select_row
            )

            photo_lbl = SelectableLabel(
                text="✓" if has_photo else "✗",
                color=(0.2, 0.8, 0.2, 1) if has_photo else (1, 0.3, 0.3, 1),
                size_hint_y=None,
                height=dp(36),
                font_size=dp(16),
                entry_id=entry_id,
                select_callback=self.select_row
            )

            self.table_grid.add_widget(id_lbl)
            self.table_grid.add_widget(nick_lbl)
            self.table_grid.add_widget(date_lbl)
            self.table_grid.add_widget(photo_lbl)

    def select_row(self, entry_id):
        """Select a table row and load its data"""
        c = self.db_conn.cursor()
        c.execute(
            "SELECT nickname, date, journal_text, photo_paths "
            "FROM journal_entries WHERE id=? AND user_id=?",
            (entry_id, self.current_user_id)
        )
        row = c.fetchone()
        if not row:
            return

        nick, date, journal_text, photo_paths = row
        self.nickname_input.text = nick or ""
        self.date_input.text = date or ""
        self.journal_input.text = journal_text or ""
        self.photo_paths = photo_paths.split("|") if photo_paths else []
        self.render_thumbs()

        for ch in self.table_grid.children:
            try:
                ch.canvas.before.clear()
            except Exception:
                pass

        for w in self.table_grid.children:
            if getattr(w, "entry_id", None) == entry_id:
                with w.canvas.before:
                    Color(1, 1, 1, 0.18)
                    Rectangle(pos=w.pos, size=w.size)

                def upd(inst, *a):
                    inst.canvas.before.clear()
                    with inst.canvas.before:
                        Color(1, 1, 1, 0.18)
                        Rectangle(pos=inst.pos, size=inst.size)

                w.bind(pos=upd, size=upd)

        self.selected_row_id = entry_id

    def on_stop(self):
        """Clean up on app exit"""
        if hasattr(self, "db_conn") and self.db_conn:
            self.db_conn.close()


if __name__ == "__main__":
    JournalApp().run()
