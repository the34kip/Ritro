fn main() {
    #[cfg(windows)]
    {
        let mut res = winresource::WindowsResource::new();
        res.set_icon("assets/icon.ico");
        res.set("ProductName", "Ritro Launcher");
        res.set("FileDescription", "RitroHub desktop launcher");
        res.set("CompanyName", "RitroHub");
        res.set("FileVersion", "0.1.0.0");
        res.set("ProductVersion", "0.1.0.0");
        if let Err(e) = res.compile() {
            eprintln!("cargo:warning=winresource could not embed icon: {e}");
        }
    }
}
