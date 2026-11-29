#include <QImage>
#include <QRectF>
#include <QQmlExtensionPlugin>
#include <QVariant>
#include <QtQml/qqml.h>
#include <algorithm>

class ArtworkBounds : public QObject {
    Q_OBJECT
public:
    using QObject::QObject;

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

class TrayArtworkPlugin : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri) override {
        qmlRegisterType<ArtworkBounds>(uri, 1, 0, "ArtworkBounds");
    }
};

#include "alpha-bounds.moc"
