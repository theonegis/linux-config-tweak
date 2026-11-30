#include <gtk/gtk.h>
#include <gmodule.h>

static const char message_resize_pending[] = "onlyoffice-message-resize-pending";

static gboolean fit_message_dialog(gpointer data)
{
    GtkWidget *dialog = data;
    g_object_set_data(G_OBJECT(dialog), message_resize_pending, NULL);
    if (!gtk_widget_get_mapped(dialog))
        return G_SOURCE_REMOVE;

    GtkAllocation size;
    int preferred_height, min_width, min_height;
    gtk_widget_get_allocation(dialog, &size);
    gtk_widget_get_preferred_height_for_width(dialog, size.width, &preferred_height, NULL);
    gtk_widget_get_size_request(dialog, &min_width, &min_height);
    if (preferred_height <= size.height)
        return G_SOURCE_REMOVE;

    // A few pixels of width can preserve the original line before adding a row of height.
    const int wider_width = size.width + 2;
    int wider_height;
    gtk_widget_get_preferred_height_for_width(dialog, wider_width, &wider_height, NULL);
    if (wider_height <= size.height && wider_width > min_width)
        gtk_widget_set_size_request(dialog, wider_width, min_height);
    else if (preferred_height > min_height)
        gtk_widget_set_size_request(dialog, min_width, preferred_height + 1);
    return G_SOURCE_REMOVE;
}

static void message_size_allocated(GtkWidget *dialog, GtkAllocation *size, gpointer data)
{
    (void)size;
    (void)data;
    if (!g_object_get_data(G_OBJECT(dialog), message_resize_pending)) {
        g_object_set_data(G_OBJECT(dialog), message_resize_pending, GINT_TO_POINTER(1));
        g_idle_add_full(G_PRIORITY_DEFAULT_IDLE, fit_message_dialog, g_object_ref(dialog), g_object_unref);
    }
}

static gboolean watch_message_dialog(GSignalInvocationHint *hint, guint count,
                                     const GValue *params, gpointer data)
{
    (void)hint;
    (void)count;
    (void)data;
    GObject *widget = g_value_get_object(&params[0]);
    if (GTK_IS_MESSAGE_DIALOG(widget) &&
        !g_signal_handler_find(widget, G_SIGNAL_MATCH_FUNC, 0, 0, NULL, G_CALLBACK(message_size_allocated), NULL)) {
        // XWayland can round the width below a text wrap threshold after GTK's first size request.
        g_signal_connect_after(widget, "size-allocate", G_CALLBACK(message_size_allocated), NULL);
        message_size_allocated(GTK_WIDGET(widget), NULL, NULL);
    }
    return TRUE;
}

static void apply_desktop_theme(GdkDisplayManager *manager, GdkDisplay *display, gpointer data)
{
    (void)manager;
    (void)data;
    GdkScreen *screen = gdk_display_get_default_screen(display);
    GtkSettings *settings = gtk_settings_get_for_screen(screen);
    g_autofree char *path = g_file_read_link("/proc/self/exe", NULL);
    g_autofree char *basename = path ? g_path_get_basename(path) : NULL;
    const char *executable = basename ? basename : g_get_prgname();

    if (g_strcmp0(executable, "DesktopEditors") == 0) {
        static gulong message_map_hook;
        if (!message_map_hook)
            message_map_hook = g_signal_add_emission_hook(g_signal_lookup("map", GTK_TYPE_WIDGET), 0,
                                                         watch_message_dialog, NULL, NULL);

        g_autoptr(GtkCssProvider) provider = gtk_css_provider_new();
        if (gtk_css_provider_load_from_data(provider,
                "messagedialog .dialog-vbox > box:not(.dialog-action-box) { padding: 8px 8px 4px; }"
                "messagedialog .dialog-vbox > .dialog-action-box { padding: 0 10px 8px; }",
                -1, NULL)) {
            gtk_style_context_add_provider_for_screen(screen, GTK_STYLE_PROVIDER(provider),
                                                      GTK_STYLE_PROVIDER_PRIORITY_USER);
        }
        return;
    }

    if (g_getenv("GTK_THEME") && *g_getenv("GTK_THEME"))
        return;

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
    GdkDisplayManager *manager = gdk_display_manager_get();
    g_signal_connect(manager, "display-opened", G_CALLBACK(apply_desktop_theme), NULL);
    GSList *displays = gdk_display_manager_list_displays(manager);
    for (GSList *entry = displays; entry; entry = entry->next)
        apply_desktop_theme(manager, entry->data, NULL);
    g_slist_free(displays);
}
