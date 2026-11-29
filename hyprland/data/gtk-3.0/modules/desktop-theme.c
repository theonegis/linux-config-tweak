#include <gtk/gtk.h>
#include <gmodule.h>

static void apply_desktop_theme(GdkDisplayManager *manager, GdkDisplay *display, gpointer data)
{
    (void)manager;
    (void)data;
    GdkScreen *screen = gdk_display_get_default_screen(display);
    GtkSettings *settings = gtk_settings_get_for_screen(screen);
    g_autofree char *path = g_file_read_link("/proc/self/exe", NULL);
    g_autofree char *basename = path ? g_path_get_basename(path) : NULL;
    const char *executable = basename ? basename : g_get_prgname();

    if (g_strcmp0(executable, "firefox") == 0 || g_strcmp0(executable, "firefox-bin") == 0) {
        g_object_set(settings, "gtk-theme-name", "Adwaita",
                     "gtk-application-prefer-dark-theme", FALSE, NULL);
        g_autoptr(GtkCssProvider) provider = gtk_css_provider_new();
        if (gtk_css_provider_load_from_data(provider,
                "window.csd decoration, window.solid-csd decoration {"
                "margin: 0; padding: 0; border: none; box-shadow: none; background: transparent;"
                "}", -1, NULL)) {
            gtk_style_context_add_provider_for_screen(screen, GTK_STYLE_PROVIDER(provider),
                                                      GTK_STYLE_PROVIDER_PRIORITY_USER);
        }
        return;
    }

    if (g_strcmp0(executable, "soffice.bin") == 0 || g_strcmp0(executable, "soffice") == 0
        || g_strcmp0(executable, "libreoffice") == 0) {
        g_object_set(settings, "gtk-theme-name", "ZorinBlue-Light",
                     "gtk-application-prefer-dark-theme", TRUE, NULL);

        const char *config_home = g_get_user_config_dir();
        g_autofree char *previous_colors = g_build_filename(config_home, "gtk-3.0", "noctalia.css", NULL);
        if (g_file_test(previous_colors, G_FILE_TEST_IS_REGULAR)) {
            g_autoptr(GtkCssProvider) provider = gtk_css_provider_new();
            if (gtk_css_provider_load_from_path(provider, previous_colors, NULL)) {
                gtk_style_context_add_provider_for_screen(screen, GTK_STYLE_PROVIDER(provider),
                                                          GTK_STYLE_PROVIDER_PRIORITY_USER);
            }
        }
        return;
    }

    g_object_set(settings, "gtk-theme-name", "ZorinGreen-Light", NULL);

    if (g_strcmp0(executable, "genoffice") == 0) {
        // Give Electron's empty GTK message dialog titlebar the same corners as the body.
        g_autoptr(GtkCssProvider) provider = gtk_css_provider_new();
        if (gtk_css_provider_load_from_data(provider,
                "messagedialog.csd > .titlebar { min-height: 0; padding: 0; margin: 0; border: 0; "
                "background-color: #ebf4f2; background-image: none; box-shadow: none; "
                "border-radius: 16px 16px 0 0; }",
                -1, NULL)) {
            gtk_style_context_add_provider_for_screen(screen, GTK_STYLE_PROVIDER(provider),
                                                      GTK_STYLE_PROVIDER_PRIORITY_USER);
        }
    }
}

G_MODULE_EXPORT void gtk_module_init(gint *argc, gchar ***argv)
{
    (void)argc;
    (void)argv;
    if (g_getenv("GTK_THEME") && *g_getenv("GTK_THEME"))
        return;

    GdkDisplayManager *manager = gdk_display_manager_get();
    g_signal_connect(manager, "display-opened", G_CALLBACK(apply_desktop_theme), NULL);
    GSList *displays = gdk_display_manager_list_displays(manager);
    for (GSList *entry = displays; entry; entry = entry->next)
        apply_desktop_theme(manager, entry->data, NULL);
    g_slist_free(displays);
}
