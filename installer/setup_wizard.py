import os
import sys
import shutil
import subprocess
import winreg
from pathlib import Path
from PyQt5.QtWidgets import (
    QApplication, QWizard, QWizardPage, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QFileDialog, QCheckBox, QTextEdit,
    QProgressBar, QMessageBox
)
from PyQt5.QtGui import QPixmap, QIcon, QFont
from PyQt5.QtCore import Qt, QThread, pyqtSignal

APP_NAME = "Filee for Windows 7"
APP_VERSION = "2.6.0"
APP_PUBLISHER = "Filee Portable Edition"
EXE_NAME = "Filee_Win7.exe"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Filee_Win7"


def resource_path(rel_path):
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, rel_path)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel_path)


def create_shortcut(target, shortcut_path, icon_path=None, args=""):
    ps_cmd = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$s = $ws.CreateShortcut("{shortcut_path}"); '
        f'$s.TargetPath = "{target}"; '
        f'$s.WorkingDirectory = "{os.path.dirname(target)}"; '
    )
    if args:
        ps_cmd += f'$s.Arguments = "{args}"; '
    if icon_path:
        ps_cmd += f'$s.IconLocation = "{icon_path}"; '
    ps_cmd += '$s.Save()'
    subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        check=False,
    )


class InstallWorker(QThread):
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(bool, str)

    def __init__(self, install_dir, do_desktop, do_context, do_startup):
        super().__init__()
        self.install_dir = install_dir
        self.do_desktop = do_desktop
        self.do_context = do_context
        self.do_startup = do_startup

    def run(self):
        try:
            self.progress.emit(10, "Closing running instances of Filee...")
            subprocess.run(
                ["taskkill", "/F", "/IM", EXE_NAME],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

            self.progress.emit(25, f"Creating directory {self.install_dir}...")
            os.makedirs(self.install_dir, exist_ok=True)
            assets_dst = os.path.join(self.install_dir, "assets")
            os.makedirs(assets_dst, exist_ok=True)

            self.progress.emit(45, f"Copying {EXE_NAME}...")
            src_exe = resource_path(os.path.join("payload", EXE_NAME))
            if not os.path.exists(src_exe):
                src_exe = resource_path(os.path.join("dist", EXE_NAME))
            dst_exe = os.path.join(self.install_dir, EXE_NAME)
            shutil.copy2(src_exe, dst_exe)

            self.progress.emit(60, "Copying assets and documentation...")
            for asset in ("filee.ico", "filee.png"):
                src_a = resource_path(os.path.join("assets", asset))
                if os.path.exists(src_a):
                    shutil.copy2(src_a, os.path.join(assets_dst, asset))

            readme_src = resource_path(os.path.join("payload", "README.md"))
            if not os.path.exists(readme_src):
                readme_src = resource_path("README.md")
            if os.path.exists(readme_src):
                shutil.copy2(readme_src, os.path.join(self.install_dir, "README.md"))

            # Copy setup executable as Uninstall.exe
            uninst_exe = os.path.join(self.install_dir, "Uninstall.exe")
            if getattr(sys, "frozen", False):
                shutil.copy2(sys.executable, uninst_exe)

            self.progress.emit(75, "Creating Start Menu and Desktop shortcuts...")
            ico_path = os.path.join(assets_dst, "filee.ico")
            start_menu = os.path.join(
                os.environ.get("APPDATA", ""),
                r"Microsoft\Windows\Start Menu\Programs\Filee",
            )
            os.makedirs(start_menu, exist_ok=True)
            create_shortcut(dst_exe, os.path.join(start_menu, f"{APP_NAME}.lnk"), ico_path)
            if os.path.exists(uninst_exe):
                create_shortcut(
                    uninst_exe,
                    os.path.join(start_menu, f"Uninstall {APP_NAME}.lnk"),
                    ico_path,
                    args="--uninstall",
                )

            if self.do_desktop:
                desktop = os.path.join(os.path.expanduser("~"), "Desktop")
                create_shortcut(dst_exe, os.path.join(desktop, "Filee.lnk"), ico_path)

            self.progress.emit(88, "Configuring Windows integration...")
            if self.do_context:
                for base in (
                    r"Software\Classes\*\shell\FileeConvert",
                    r"Software\Classes\Directory\shell\FileeConvert",
                ):
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
                        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "Convert with Filee")
                        winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, f'"{dst_exe}",0')
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\command") as k:
                        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{dst_exe}" "%1"')

            if self.do_startup:
                with winreg.CreateKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run",
                ) as k:
                    winreg.SetValueEx(k, "FileeWin7Portable", 0, winreg.REG_SZ, f'"{dst_exe}" --tray')
            else:
                try:
                    with winreg.OpenKey(
                        winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion\Run",
                        0,
                        winreg.KEY_SET_VALUE,
                    ) as k:
                        for value_name in ("FileeWin7Portable", "Filee_Win7"):
                            try:
                                winreg.DeleteValue(k, value_name)
                            except FileNotFoundError:
                                pass
                except OSError:
                    pass

            self.progress.emit(95, "Registering in Programs and Features...")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
                winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
                winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, APP_PUBLISHER)
                winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, dst_exe)
                winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, self.install_dir)
                if os.path.exists(uninst_exe):
                    winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'"{uninst_exe}" --uninstall')

            self.progress.emit(100, "Installation complete.")
            self.finished.emit(True, dst_exe)
        except Exception as e:
            self.finished.emit(False, str(e))


class WelcomePage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle(f"Welcome to the {APP_NAME} Setup Wizard")
        self.setSubTitle(f"Version {APP_VERSION} — Offline File Converter & Donut Menu")
        layout = QHBoxLayout()
        img_label = QLabel()
        pix = QPixmap(resource_path(os.path.join("assets", "filee.png")))
        if not pix.isNull():
            img_label.setPixmap(pix.scaled(140, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        img_label.setAlignment(Qt.AlignTop)
        layout.addWidget(img_label)

        text = QLabel(
            f"This wizard will guide you through the installation of {APP_NAME}.\n\n"
            "Filee provides instant, lossless offline file conversion right from your "
            "Desktop and Windows Explorer via the Donut Menu (hold Ctrl or Ctrl+Drag).\n\n"
            "Click Next to continue."
        )
        text.setWordWrap(True)
        layout.addWidget(text, 1)
        self.setLayout(layout)


class LicensePage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Information & License")
        self.setSubTitle("Please review the application information before installing.")
        layout = QVBoxLayout()
        viewer = QTextEdit()
        viewer.setReadOnly(True)
        sections = []
        for rel_path, heading in (
            ("LICENSE", "APPLICATION LICENSE"),
            ("THIRD_PARTY_NOTICES.md", "THIRD-PARTY NOTICES"),
        ):
            path = resource_path(os.path.join("payload", rel_path))
            if not os.path.exists(path):
                path = resource_path(rel_path)
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    sections.append(heading + "\n\n" + f.read())
        viewer.setPlainText("\n\n".join(sections) or f"{APP_NAME} v{APP_VERSION}")
        layout.addWidget(viewer)
        self.setLayout(layout)


class DestPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Select Destination Location")
        self.setSubTitle(f"Where should {APP_NAME} be installed?")
        layout = QVBoxLayout()
        layout.addWidget(QLabel(f"Setup will install {APP_NAME} into the following folder.\n"))
        row = QHBoxLayout()
        default_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs", "Filee")
        self.path_edit = QLineEdit(default_dir)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self.browse)
        row.addWidget(self.path_edit, 1)
        row.addWidget(browse_btn)
        layout.addLayout(row)
        layout.addStretch()
        self.setLayout(layout)

    def browse(self):
        chosen = QFileDialog.getExistingDirectory(self, "Select Destination Folder", self.path_edit.text())
        if chosen:
            self.path_edit.setText(os.path.join(chosen, "Filee") if not chosen.endswith("Filee") else chosen)


class TasksPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Select Additional Tasks")
        self.setSubTitle("Which additional tasks should be performed?")
        layout = QVBoxLayout()
        self.cb_desktop = QCheckBox("Create a desktop shortcut")
        self.cb_desktop.setChecked(True)
        self.cb_context = QCheckBox('Install Explorer context menu "Convert with Filee"')
        self.cb_context.setChecked(True)
        self.cb_startup = QCheckBox("Run Filee at Windows startup")
        self.cb_startup.setChecked(True)
        layout.addWidget(self.cb_desktop)
        layout.addWidget(self.cb_context)
        layout.addWidget(self.cb_startup)
        layout.addStretch()
        self.setLayout(layout)


class InstallPage(QWizardPage):
    def __init__(self, dest_page, tasks_page):
        super().__init__()
        self.dest_page = dest_page
        self.tasks_page = tasks_page
        self.done = False
        self.installed_exe = ""
        self.setTitle("Installing")
        self.setSubTitle(f"Please wait while {APP_NAME} is being installed.")
        layout = QVBoxLayout()
        self.status_label = QLabel("Preparing installation...")
        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        layout.addWidget(self.status_label)
        layout.addWidget(self.pbar)
        layout.addStretch()
        self.setLayout(layout)

    def initializePage(self):
        self.done = False
        self.wizard().button(QWizard.BackButton).setEnabled(False)
        self.wizard().button(QWizard.CancelButton).setEnabled(False)
        self.worker = InstallWorker(
            self.dest_page.path_edit.text().strip(),
            self.tasks_page.cb_desktop.isChecked(),
            self.tasks_page.cb_context.isChecked(),
            self.tasks_page.cb_startup.isChecked(),
        )
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()

    def on_progress(self, val, msg):
        self.pbar.setValue(val)
        self.status_label.setText(msg)

    def on_finished(self, ok, info):
        if ok:
            self.done = True
            self.installed_exe = info
            self.completeChanged.emit()
            self.wizard().next()
        else:
            QMessageBox.critical(self, "Installation Error", f"Failed to install:\n{info}")
            self.wizard().reject()

    def isComplete(self):
        return self.done


class FinishPage(QWizardPage):
    def __init__(self, install_page):
        super().__init__()
        self.install_page = install_page
        self.setTitle(f"Completing the {APP_NAME} Setup Wizard")
        self.setSubTitle("Setup has finished installing Filee on your computer.")
        layout = QVBoxLayout()
        self.cb_launch = QCheckBox("Launch Filee")
        self.cb_launch.setChecked(True)
        layout.addWidget(QLabel("Click Finish to exit Setup."))
        layout.addWidget(self.cb_launch)
        layout.addStretch()
        self.setLayout(layout)

    def validatePage(self):
        if self.cb_launch.isChecked() and os.path.exists(self.install_page.installed_exe):
            subprocess.Popen([self.install_page.installed_exe, "--tray"], close_fds=True)
        return True


def run_uninstall():
    reply = QMessageBox.question(
        None,
        f"Uninstall {APP_NAME}",
        f"Are you sure you want to completely remove {APP_NAME} and all of its components?",
        QMessageBox.Yes | QMessageBox.No,
    )
    if reply != QMessageBox.Yes:
        return
    subprocess.run(
        ["taskkill", "/F", "/IM", EXE_NAME],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    for key in (
        r"Software\Classes\*\shell\FileeConvert\command",
        r"Software\Classes\*\shell\FileeConvert",
        r"Software\Classes\Directory\shell\FileeConvert\command",
        r"Software\Classes\Directory\shell\FileeConvert",
        UNINSTALL_KEY,
    ):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as k:
            winreg.DeleteValue(k, "Filee_Win7")
    except OSError:
        pass
    desktop_lnk = os.path.join(os.path.expanduser("~"), "Desktop", "Filee.lnk")
    if os.path.exists(desktop_lnk):
        os.remove(desktop_lnk)
    start_menu = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Filee")
    if os.path.isdir(start_menu):
        for filename in (f"{APP_NAME}.lnk", f"Uninstall {APP_NAME}.lnk"):
            shortcut = os.path.join(start_menu, filename)
            if os.path.isfile(shortcut):
                os.remove(shortcut)
        if not os.listdir(start_menu):
            os.rmdir(start_menu)
    QMessageBox.information(None, f"Uninstall {APP_NAME}", f"{APP_NAME} has been uninstalled.")


def main():
    app = QApplication(sys.argv)
    ico = resource_path(os.path.join("assets", "filee.ico"))
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))

    if "--uninstall" in sys.argv:
        run_uninstall()
        return

    wizard = QWizard()
    wizard.setWindowTitle(f"{APP_NAME} Setup")
    wizard.setWizardStyle(QWizard.ModernStyle)
    wizard.resize(560, 420)

    welcome = WelcomePage()
    lic = LicensePage()
    dest = DestPage()
    tasks = TasksPage()
    install = InstallPage(dest, tasks)
    finish = FinishPage(install)

    wizard.addPage(welcome)
    wizard.addPage(lic)
    wizard.addPage(dest)
    wizard.addPage(tasks)
    wizard.addPage(install)
    wizard.addPage(finish)

    wizard.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
