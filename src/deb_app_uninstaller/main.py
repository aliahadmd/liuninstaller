from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

from . import __version__
from . import actions, scanner
from .models import AppEntry, LeftoverItem


APP_ID = "io.github.liuninstaller.LiUninstaller"


class AppRow(Gtk.ListBoxRow):
    def __init__(self, entry: AppEntry) -> None:
        super().__init__()
        self.entry = entry

        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        outer.set_margin_top(8)
        outer.set_margin_bottom(8)
        outer.set_margin_start(10)
        outer.set_margin_end(10)

        self.check = Gtk.CheckButton()
        outer.append(self.check)

        icon_name = entry.icon or "application-x-executable-symbolic"
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(32)
        outer.append(icon)

        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        labels.set_hexpand(True)

        title = Gtk.Label(label=entry.name, xalign=0)
        title.set_ellipsize(Pango.EllipsizeMode.END)
        title.add_css_class("heading")
        labels.append(title)

        subtitle = Gtk.Label(label=f"{entry.package}  {entry.version}", xalign=0)
        subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        subtitle.add_css_class("dim-label")
        subtitle.add_css_class("caption")
        labels.append(subtitle)

        outer.append(labels)
        self.set_child(outer)


class LeftoverRow(Gtk.ListBoxRow):
    def __init__(self, item: LeftoverItem) -> None:
        super().__init__()
        self.item = item

        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        outer.set_margin_top(8)
        outer.set_margin_bottom(8)
        outer.set_margin_start(10)
        outer.set_margin_end(10)

        self.check = Gtk.CheckButton()
        outer.append(self.check)

        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        labels.set_hexpand(True)

        title = Gtk.Label(label=item.path, xalign=0)
        title.set_ellipsize(Pango.EllipsizeMode.END)
        labels.append(title)

        subtitle = Gtk.Label(
            label=f"{item.scope} {item.kind}  {item.size_label}", xalign=0
        )
        subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        subtitle.add_css_class("dim-label")
        subtitle.add_css_class("caption")
        labels.append(subtitle)

        outer.append(labels)
        self.set_child(outer)


class UninstallerWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app)
        self.set_title("LiUninstaller")
        self.set_icon_name("liuninstaller")
        self.set_default_size(1120, 720)

        self.entries: list[AppEntry] = []
        self.leftovers: list[LeftoverItem] = []
        self.selected_entry: AppEntry | None = None

        self._build_ui()
        self.reload_apps()

    def _build_ui(self) -> None:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        header = Adw.HeaderBar()
        title = Adw.WindowTitle(title="LiUninstaller", subtitle=f"Version {__version__}")
        header.set_title_widget(title)

        refresh_button = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh_button.set_tooltip_text("Scan installed applications")
        refresh_button.connect("clicked", lambda *_: self.reload_apps(notify_on_finish=True))
        header.pack_start(refresh_button)

        self.system_check = Gtk.CheckButton(label="Show system packages")
        self.system_check.connect(
            "toggled", lambda *_: self.reload_apps(notify_on_finish=True)
        )
        header.pack_end(self.system_check)

        root.append(header)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        root.append(paned)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.set_size_request(430, -1)
        left.set_margin_top(10)
        left.set_margin_bottom(10)
        left.set_margin_start(10)
        left.set_margin_end(6)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search installed apps")
        self.search.connect("search-changed", lambda *_: self.apply_filter())
        left.append(self.search)

        app_scroller = Gtk.ScrolledWindow()
        app_scroller.set_vexpand(True)
        self.app_list = Gtk.ListBox()
        self.app_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.app_list.connect("row-selected", self.on_app_selected)
        app_scroller.set_child(self.app_list)
        left.append(app_scroller)

        self.status = Gtk.Label(label="", xalign=0)
        self.status.add_css_class("dim-label")
        left.append(self.status)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        right.set_margin_top(10)
        right.set_margin_bottom(10)
        right.set_margin_start(6)
        right.set_margin_end(10)

        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.name_label = Gtk.Label(label="Select an application", xalign=0)
        self.name_label.add_css_class("title-2")
        details.append(self.name_label)
        self.package_label = Gtk.Label(label="", xalign=0)
        self.package_label.add_css_class("dim-label")
        details.append(self.package_label)
        self.summary_label = Gtk.Label(label="", xalign=0)
        self.summary_label.set_wrap(True)
        details.append(self.summary_label)
        right.append(details)

        actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.remove_button = Gtk.Button(label="Uninstall")
        self.remove_button.connect("clicked", lambda *_: self.confirm_uninstall(False))
        actions_box.append(self.remove_button)

        self.purge_button = Gtk.Button(label="Purge")
        self.purge_button.add_css_class("destructive-action")
        self.purge_button.connect("clicked", lambda *_: self.confirm_uninstall(True))
        actions_box.append(self.purge_button)

        self.scan_button = Gtk.Button(label="Scan Leftovers")
        self.scan_button.connect("clicked", lambda *_: self.scan_leftovers())
        actions_box.append(self.scan_button)

        self.clean_button = Gtk.Button(label="Delete Leftovers")
        self.clean_button.add_css_class("destructive-action")
        self.clean_button.connect("clicked", lambda *_: self.confirm_cleanup())
        actions_box.append(self.clean_button)

        self.autoremove_button = Gtk.Button(label="Autoremove")
        self.autoremove_button.connect("clicked", lambda *_: self.confirm_autoremove())
        actions_box.append(self.autoremove_button)

        right.append(actions_box)

        leftovers_header = Gtk.Label(label="Leftovers", xalign=0)
        leftovers_header.add_css_class("heading")
        right.append(leftovers_header)

        leftover_scroller = Gtk.ScrolledWindow()
        leftover_scroller.set_vexpand(True)
        self.leftover_list = Gtk.ListBox()
        leftover_scroller.set_child(self.leftover_list)
        right.append(leftover_scroller)

        log_header = Gtk.Label(label="Activity", xalign=0)
        log_header.add_css_class("heading")
        right.append(log_header)

        log_scroller = Gtk.ScrolledWindow()
        log_scroller.set_min_content_height(120)
        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_monospace(True)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        log_scroller.set_child(self.log_view)
        right.append(log_scroller)

        paned.set_start_child(left)
        paned.set_end_child(right)
        self.set_content(root)
        self._update_buttons()

    def reload_apps(self, notify_on_finish: bool = False) -> None:
        self.status.set_text("Scanning installed applications...")
        self._set_busy(True)
        include_system = self.system_check.get_active()

        def worker() -> None:
            try:
                entries = scanner.list_applications(include_system)
                GLib.idle_add(self._load_apps, entries, None, notify_on_finish)
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._load_apps, [], str(exc), notify_on_finish)

        threading.Thread(target=worker, daemon=True).start()

    def _load_apps(
        self, entries: list[AppEntry], error: str | None, notify_on_finish: bool
    ) -> bool:
        self._clear_list(self.app_list)
        self.entries = entries
        self.selected_entry = None
        self.leftovers = []
        self._clear_list(self.leftover_list)

        if error:
            self.status.set_text("Scan failed")
            self._append_log(error)
        else:
            for entry in entries:
                row = AppRow(entry)
                row.check.connect("toggled", lambda *_: self._update_buttons())
                self.app_list.append(row)
            self.status.set_text(f"{len(entries)} applications found")
        self._set_busy(False)
        self._update_details(None)
        self._update_buttons()
        self.apply_filter()
        if notify_on_finish:
            self._play_completion_sound()
        return False

    def apply_filter(self) -> None:
        needle = self.search.get_text().casefold().strip()
        row = self.app_list.get_first_child()
        visible_count = 0
        while row:
            next_row = row.get_next_sibling()
            if isinstance(row, AppRow):
                haystack = f"{row.entry.name} {row.entry.package} {row.entry.summary}".casefold()
                visible = needle in haystack
                row.set_visible(visible)
                if visible:
                    visible_count += 1
            row = next_row
        if self.entries:
            self.status.set_text(f"{visible_count} of {len(self.entries)} applications shown")

    def on_app_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if isinstance(row, AppRow):
            self.selected_entry = row.entry
            self._update_details(row.entry)
        else:
            self.selected_entry = None
            self._update_details(None)
        self._update_buttons()

    def confirm_uninstall(self, purge: bool) -> None:
        entries = self._checked_entries()
        if not entries and self.selected_entry:
            entries = [self.selected_entry]
        if not entries:
            self._append_log("Select one or more applications first.")
            return

        operation = "Purge" if purge else "Uninstall"
        package_list = ", ".join(entry.package for entry in entries)
        self._confirm(
            f"{operation} selected packages?",
            f"{operation} will run through apt with administrator permission:\n{package_list}",
            operation,
            lambda: self._run_uninstall(entries, purge),
        )

    def _run_uninstall(self, entries: list[AppEntry], purge: bool) -> None:
        packages = [entry.package for entry in entries]
        self._run_action(
            "Running package removal...",
            lambda: actions.remove_packages(packages, purge=purge),
            reload_after=True,
        )

    def scan_leftovers(self) -> None:
        entry = self.selected_entry
        if not entry:
            self._append_log("Select an application before scanning leftovers.")
            return
        self.status.set_text(f"Scanning leftovers for {entry.name}...")
        self._set_busy(True)

        def worker() -> None:
            try:
                leftovers = scanner.scan_leftovers(entry)
                GLib.idle_add(self._load_leftovers, leftovers, None, True)
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._load_leftovers, [], str(exc), True)

        threading.Thread(target=worker, daemon=True).start()

    def _load_leftovers(
        self, leftovers: list[LeftoverItem], error: str | None, notify_on_finish: bool
    ) -> bool:
        self._clear_list(self.leftover_list)
        self.leftovers = leftovers
        if error:
            self._append_log(error)
            self.status.set_text("Leftover scan failed")
        else:
            for item in leftovers:
                row = LeftoverRow(item)
                row.check.connect("toggled", lambda *_: self._update_buttons())
                self.leftover_list.append(row)
            self.status.set_text(f"{len(leftovers)} leftovers found")
        self._set_busy(False)
        self._update_buttons()
        if notify_on_finish:
            self._play_completion_sound()
        return False

    def confirm_cleanup(self) -> None:
        items = self._checked_leftovers()
        if not items:
            self._append_log("Select leftover files or folders first.")
            return
        self._confirm(
            "Delete selected leftovers?",
            "Selected files and folders will be permanently deleted.",
            "Delete",
            lambda: self._run_cleanup(items),
        )

    def _run_cleanup(self, items: list[LeftoverItem]) -> None:
        self._run_action(
            "Deleting selected leftovers...",
            lambda: actions.delete_leftovers(items),
            reload_after=False,
        )

    def confirm_autoremove(self) -> None:
        self._confirm(
            "Run apt autoremove?",
            "Unused dependencies selected by apt will be removed with administrator permission.",
            "Autoremove",
            lambda: self._run_action(
                "Running apt autoremove...",
                actions.autoremove,
                reload_after=True,
            ),
        )

    def _run_action(self, message: str, func, reload_after: bool) -> None:
        self.status.set_text(message)
        self._set_busy(True)

        def worker() -> None:
            try:
                result = func()
                GLib.idle_add(self._finish_action, result, None, reload_after)
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._finish_action, None, str(exc), reload_after)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_action(self, result, error: str | None, reload_after: bool) -> bool:
        self._set_busy(False)
        if error:
            self.status.set_text("Action failed")
            self._append_log(error)
            self._play_completion_sound()
            return False

        output = ""
        if result.stdout:
            output += result.stdout
        if result.stderr:
            output += ("\n" if output else "") + result.stderr
        self._append_log(output or f"Command exited with code {result.returncode}")
        self.status.set_text("Action finished" if result.returncode == 0 else "Action failed")
        if reload_after:
            self.reload_apps(notify_on_finish=True)
        else:
            self._update_buttons()
            self._play_completion_sound()
        return False

    def _confirm(
        self,
        heading: str,
        body: str,
        action_label: str,
        callback,
    ) -> None:
        dialog = Adw.MessageDialog.new(self, heading, body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("run", action_label)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        try:
            dialog.set_response_appearance("run", Adw.ResponseAppearance.DESTRUCTIVE)
        except AttributeError:
            pass
        dialog.connect("response", lambda _dialog, response: callback() if response == "run" else None)
        dialog.present()

    def _update_details(self, entry: AppEntry | None) -> None:
        if not entry:
            self.name_label.set_text("Select an application")
            self.package_label.set_text("")
            self.summary_label.set_text("")
            return

        size = f"{entry.installed_size_kb / 1024:.1f} MB" if entry.installed_size_kb else "unknown size"
        gui = "GUI app" if entry.is_gui else "package"
        self.name_label.set_text(entry.name)
        self.package_label.set_text(f"{entry.package}  {entry.version}  {gui}  {size}")
        self.summary_label.set_text(entry.summary)

    def _update_buttons(self) -> None:
        has_selection = bool(self.selected_entry)
        has_leftovers = bool(self.leftovers)
        self.remove_button.set_sensitive(has_selection or bool(self._checked_entries()))
        self.purge_button.set_sensitive(has_selection or bool(self._checked_entries()))
        self.scan_button.set_sensitive(has_selection)
        self.clean_button.set_sensitive(has_leftovers)

    def _checked_entries(self) -> list[AppEntry]:
        checked: list[AppEntry] = []
        row = self.app_list.get_first_child()
        while row:
            next_row = row.get_next_sibling()
            if isinstance(row, AppRow) and row.check.get_active():
                checked.append(row.entry)
            row = next_row
        return checked

    def _checked_leftovers(self) -> list[LeftoverItem]:
        checked: list[LeftoverItem] = []
        row = self.leftover_list.get_first_child()
        while row:
            next_row = row.get_next_sibling()
            if isinstance(row, LeftoverRow) and row.check.get_active():
                checked.append(row.item)
            row = next_row
        return checked

    def _append_log(self, text: str) -> None:
        if not text:
            return
        buffer = self.log_view.get_buffer()
        end = buffer.get_end_iter()
        prefix = "\n" if buffer.get_char_count() else ""
        buffer.insert(end, f"{prefix}{text.strip()}\n")

    def _play_completion_sound(self) -> None:
        display = Gdk.Display.get_default()
        if display:
            display.beep()

    def _set_busy(self, busy: bool) -> None:
        if not busy:
            self.autoremove_button.set_sensitive(True)
            self._update_buttons()
            return
        self.remove_button.set_sensitive(not busy)
        self.purge_button.set_sensitive(not busy)
        self.scan_button.set_sensitive(not busy)
        self.clean_button.set_sensitive(not busy)
        self.autoremove_button.set_sensitive(not busy)

    def _clear_list(self, listbox: Gtk.ListBox) -> None:
        row = listbox.get_first_child()
        while row:
            next_row = row.get_next_sibling()
            listbox.remove(row)
            row = next_row


class UninstallerApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID)

    def do_activate(self) -> None:
        window = self.props.active_window
        if window is None:
            window = UninstallerWindow(self)
        window.present()


def main(argv: list[str] | None = None) -> int:
    app = UninstallerApplication()
    return app.run(argv)
