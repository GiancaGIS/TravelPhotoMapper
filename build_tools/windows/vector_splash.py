"""Use Tk 9's SVG reader before the one-file app has extracted Qt."""
from pathlib import Path

from PyInstaller.archive.writers import SplashWriter
from PyInstaller.building import splash_templates as templates
from PyInstaller.building.splash import Splash
from PyInstaller.utils.win32.winmanifest import create_application_manifest


def dpi_manifest():
    # Keep PyInstaller's long-path, compatibility and execution-level defaults.
    xml = create_application_manifest().decode("utf-8")
    if xml.count("</windowsSettings>") != 1:
        raise ValueError("Review PyInstaller's Windows manifest template")
    return xml.replace("</windowsSettings>", """
      <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true/pm</dpiAware>
      <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2, PerMonitor</dpiAwareness>
    </windowsSettings>""")


def text_value(value):
    # Keep script offsets ASCII-safe and user-controlled metadata out of Tcl syntax.
    return "[encoding convertfrom utf-8 [binary decode hex " + value.encode().hex() + "]]"


class VectorSplash(Splash):
    def __init__(self, path, binaries, datas, title, caption):
        self.title = title
        self.caption = caption
        super().__init__(str(path), binaries, datas, center="active", always_on_top=False)

    def generate_script(self):
        # Reuse the pinned bootloader's IPC and placement. Tk reads SVG directly
        # from the resource and draws native text over the scaled landscape.
        image = """
set width [winfo screenwidth .]
set height [winfo screenheight .]
if {[info exists _pyi_screen_geometry]} {
    set width $_pyi_screen_geometry(width)
    set height $_pyi_screen_geometry(height)
}
set scale [expr {min([winfo fpixels . 1i]/96.0, 0.9*$width/620, 0.9*$height/352)}]
set target [expr {round(620*$scale)}]
image create photo splash_image -data $_image_data -format [list svg -scaletowidth $target]
unset _image_data
"""
        labels = """
proc label {x y size color value} {
    global scale
    set font [list {Segoe UI} [expr {-round($size*$scale)}] bold]
    set limit [expr {480*$scale}]
    if {[font measure $font $value] > $limit} {
        while {[string length $value] && [font measure $font "$value..."] > $limit} {
            set value [string range $value 0 end-1]
        }
        append value ...
    }
    .root.canvas create text [expr {$x*$scale}] [expr {$y*$scale}] -anchor w -font $font -fill $color -text $value
}
"""
        script = "\n".join((
            templates.ipc_script, image, templates.splash_canvas_setup, labels,
            f"label 101 54 30 #0e383d {text_value(self.title)}",
            f"label 32 322 14 #c1dfd9 {text_value(self.caption)}",
            templates.transparent_setup, templates.pack_widgets, templates.position_window, templates.raise_window,
        ))
        Path(self.script_name).write_text(script, encoding="ascii")
        return script

    def assemble(self):
        # Splash.assemble() only accepts bitmap inputs. Preserve SVG bytes in
        # the same resource format used by the stock PyInstaller bootloader.
        SplashWriter(
            self.name, self.splash_requirements, Path(self.tcl_lib).name, Path(self.tk_lib).name,
            self.tcl_data_dir, self.tk_data_dir, self.image_file, self.script, self._CENTER_MODES[self.center],
        )
