#include <QDir>
#include <QElapsedTimer>
#include <QGuiApplication>
#include <QIcon>
#include <QImage>
#include <QImageReader>
#include <QPointer>
#include <QQmlExtensionPlugin>
#include <QQuickItem>
#include <QQuickWindow>
#include <QRectF>
#include <QSaveFile>
#include <QSet>
#include <QTextStream>
#include <QTimer>
#include <QUrl>
#include <QVariant>
#include <QtQml/qqml.h>
#include <algorithm>
#include <qpa/qplatformnativeinterface.h>
#include <wayland-client-core.h>

#include "app-artwork.h"

class ArtworkBounds : public QObject {
    Q_OBJECT
public:
    using QObject::QObject;

    Q_INVOKABLE QString appIconArtwork(const QUrl &source) const {
        if (!source.isLocalFile())
            return source.toString();
        return QStringLiteral("image://colloid-app/")
            + QString::fromLatin1(source.toEncoded().toBase64(QByteArray::Base64UrlEncoding | QByteArray::OmitTrailingEquals));
    }

    Q_INVOKABLE bool needsDockEdgeForSource(const QUrl &source) const {
        QUrl artwork = source;
        if (source.scheme() == "image" && source.host() == "colloid-app") {
            artwork = AppArtworkProvider::sourceUrl(source.path().mid(1));
            if (!AppArtworkProvider::isColloidThemeIcon(artwork))
                return false;
        }
        if (artwork.isLocalFile()) {
            QImageReader reader(artwork.toLocalFile());
            const QSize size = reader.size();
            if (!size.isValid() || size.width() != size.height())
                return false;
            reader.setScaledSize(QSize(128, 128));
            return needsDockEdge(reader.read());
        }
        if (source.scheme() == "image" && source.host() == "icon") {
            const QString iconName = source.path().mid(1);
            return needsDockEdge(QIcon::fromTheme(iconName).pixmap(128, 128).toImage());
        }
        return false;
    }

    bool needsDockEdge(const QVariant &grab) const {
        const QImage image = qvariant_cast<QImage>(grab).convertToFormat(QImage::Format_RGBA8888);
        if (image.size() != QSize(128, 128))
            return false;

        int left = 128, top = 128, right = -1, bottom = -1, opaque = 0;
        for (int y = 0; y < 128; ++y) {
            const auto *line = image.constScanLine(y);
            for (int x = 0; x < 128; ++x) {
                if (line[4 * x + 3] < 224)
                    continue;
                left = std::min(left, x);
                top = std::min(top, y);
                right = std::max(right, x);
                bottom = std::max(bottom, y);
                ++opaque;
            }
        }

        // Match the outer bounds and substantial rounded plate of the Colloid Dock icons.
        if (std::abs(left - 8) > 2 || std::abs(top - 8) > 2 ||
            std::abs(right - 119) > 2 || std::abs(bottom - 119) > 2 ||
            opaque < 11300 || opaque > 12300)
            return false;
        for (const auto &corner : {QPoint(12, 12), QPoint(115, 12), QPoint(12, 115), QPoint(115, 115)}) {
            if (image.pixelColor(corner).alpha() >= 96)
                return false;
        }

        const auto neutral = [](QColor pixel) {
            const auto low = std::min({pixel.red(), pixel.green(), pixel.blue()});
            const auto high = std::max({pixel.red(), pixel.green(), pixel.blue()});
            return pixel.alpha() >= 224 && high - low <= 18;
        };
        int paleSides = 0, rimSides = 0;
        for (int side = 0; side < 4; ++side) {
            int light = 0;
            int rim = 0;
            for (int along = 32; along < 96; ++along) {
                const auto sample = [&](int inset) {
                    switch (side) {
                    case 0: return image.pixelColor(left + inset, along);
                    case 1: return image.pixelColor(right - inset, along);
                    case 2: return image.pixelColor(along, top + inset);
                    default: return image.pixelColor(along, bottom - inset);
                    }
                };
                const QColor inside = sample(6);
                if (neutral(inside) && std::min({inside.red(), inside.green(), inside.blue()}) >= 224)
                    ++light;
                const QColor edge = sample(1);
                if (neutral(edge) && inside.red() + inside.green() + inside.blue()
                    - edge.red() - edge.green() - edge.blue() >= 54)
                    ++rim;
            }
            if (rim >= 40)
                ++rimSides;
            if (light >= 48)
                ++paleSides;
        }
        return paleSides >= 3 && rimSides < 2;
    }

    Q_INVOKABLE QRectF measure(const QVariant &grab) const {
        const QImage image = qvariant_cast<QImage>(grab).convertToFormat(QImage::Format_RGBA8888);
        if (image.isNull())
            return {};

        int peakAlpha = 0;
        for (int y = 0; y < image.height(); ++y) {
            const auto *line = image.constScanLine(y);
            for (int x = 0; x < image.width(); ++x)
                peakAlpha = std::max(peakAlpha, static_cast<int>(line[x * 4 + 3]));
        }

        // Exclude the barely visible fringe of antialiasing and drop shadows.
        const int threshold = std::max(1, (peakAlpha * 18 + 99) / 100);
        int left = image.width();
        int top = image.height();
        int right = -1;
        int bottom = -1;
        for (int y = 0; y < image.height(); ++y) {
            const auto *line = image.constScanLine(y);
            for (int x = 0; x < image.width(); ++x) {
                if (line[x * 4 + 3] < threshold)
                    continue;
                left = std::min(left, x);
                right = std::max(right, x);
                top = std::min(top, y);
                bottom = std::max(bottom, y);
            }
        }
        if (right < left)
            return {};
        const auto width = static_cast<double>(image.width());
        const auto height = static_cast<double>(image.height());
        return QRectF(left / width, top / height, (right - left + 1) / width, (bottom - top + 1) / height);
    }
};

class DockIconGeometry : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool active MEMBER m_active NOTIFY activeChanged)
    Q_PROPERTY(QQuickItem* icon MEMBER m_icon)
    Q_PROPERTY(QStringList addresses MEMBER m_addresses)
    Q_PROPERTY(QString edge MEMBER m_edge)

public:
    explicit DockIconGeometry(QObject *parent = nullptr) : QObject(parent) {
        activeIcons().insert(this);
        startSampler();
    }

    ~DockIconGeometry() override {
        activeIcons().remove(this);
    }

signals:
    void activeChanged();

private:
    static QSet<DockIconGeometry *> &activeIcons() {
        static QSet<DockIconGeometry *> icons;
        return icons;
    }

    static void startSampler() {
        static const auto sampler = []() -> QTimer * {
            const auto runtime = qEnvironmentVariable("XDG_RUNTIME_DIR");
            const auto signature = qEnvironmentVariable("HYPRLAND_INSTANCE_SIGNATURE");
            if (!QDir::isAbsolutePath(runtime) || signature.isEmpty() || signature.contains('/') ||
                signature == "." || signature == ".." || !QGuiApplication::platformName().startsWith("wayland"))
                return nullptr;

            const auto path = QDir(runtime).filePath("hypr/" + signature + "/dms-dock-icons-v1");
            auto *timer = new QTimer(qApp);
            // Ancestor transforms move icons without changing the icon's own geometry properties.
            connect(timer, &QTimer::timeout, timer, [path, previous = QByteArray{}, lastWrite = QElapsedTimer{}]() mutable {
                QStringList rows;
                for (const auto *icon : activeIcons())
                    icon->appendRows(rows);
                rows.removeDuplicates();
                rows.sort();
                const auto bytes = rows.join('\n').toUtf8();
                if (bytes == previous && (bytes.isEmpty() || !lastWrite.hasExpired(1000)))
                    return;
                QSaveFile file(path);
                if (file.open(QIODevice::WriteOnly) && file.write(bytes) == bytes.size() && file.commit()) {
                    previous = bytes;
                    lastWrite.start();
                }
            });
            timer->start(100);
            return timer;
        }();
        Q_UNUSED(sampler);
    }

    void appendRows(QStringList &rows) const {
        if (!m_active || m_addresses.isEmpty() || !m_icon ||
            (m_edge != "left" && m_edge != "right" && m_edge != "top" && m_edge != "bottom"))
            return;
        auto *window = m_icon->window();
        if (!window || !window->isExposed())
            return;

        auto box = m_icon->mapRectToScene(m_icon->boundingRect());
        for (auto *item = m_icon.data(); item; item = item->parentItem()) {
            if (!item->isVisible() || item->opacity() <= 0)
                return;
            if (item->clip())
                box = box.intersected(item->mapRectToScene(item->boundingRect()));
        }
        box = box.intersected(QRectF(QPointF(), QSizeF(window->size())));
        if (box.isEmpty())
            return;

        auto *native = QGuiApplication::platformNativeInterface();
        auto *proxy = native ? static_cast<wl_proxy *>(native->nativeResourceForWindow("surface", window)) : nullptr;
        if (!proxy)
            return;

        // The compositor has the surface origin. Send logical coordinates inside that surface.
        QString suffix;
        QTextStream stream(&suffix);
        stream << ' ' << QCoreApplication::applicationPid() << ' ' << wl_proxy_get_id(proxy) << ' ' << m_edge
               << ' ' << box.x() << ' ' << box.y() << ' ' << box.width() << ' ' << box.height();
        for (const auto &address : m_addresses) {
            bool valid = false;
            const auto id = address.toULongLong(&valid, 16);
            if (valid && id != 0)
                rows.append(QString::number(id, 16) + suffix);
        }
    }

    bool m_active = false;
    QPointer<QQuickItem> m_icon;
    QStringList m_addresses;
    QString m_edge;
};

class TrayArtworkPlugin : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri) override {
        qmlRegisterType<ArtworkBounds>(uri, 1, 0, "ArtworkBounds");
        qmlRegisterType<DockIconGeometry>(uri, 1, 0, "DockIconGeometry");
    }

    void initializeEngine(QQmlEngine *engine, const char *) override {
        engine->addImageProvider("colloid-app", new AppArtworkProvider);
    }
};

#include "alpha-bounds.moc"
