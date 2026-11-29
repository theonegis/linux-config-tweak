#pragma once

#include <QImageReader>
#include <QPainter>
#include <QQuickImageProvider>
#include <QUrl>

class AppArtworkProvider : public QQuickImageProvider {
public:
    AppArtworkProvider() : QQuickImageProvider(Image) {}

    QImage requestImage(const QString &id, QSize *size, const QSize &requestedSize) override {
        const QUrl source = QUrl::fromEncoded(QByteArray::fromBase64(id.toLatin1(), QByteArray::Base64UrlEncoding));
        if (!source.isLocalFile())
            return {};

        const int canvas = qBound(128, qMax(requestedSize.width(), requestedSize.height()), 512);
        QImageReader reader(source.toLocalFile());
        reader.setScaledSize(reader.size().scaled(canvas, canvas, Qt::KeepAspectRatio));
        const QImage image = reader.read().convertToFormat(QImage::Format_ARGB32_Premultiplied);
        if (image.isNull())
            return {};
        if (size)
            *size = QSize(canvas, canvas);

        const QRect ink = visibleBounds(image, 48);
        if (ink.isNull() || matchesColloidPlate(image))
            return image;

        const qreal unit = canvas / 128.0;
        QImage result(canvas, canvas, QImage::Format_ARGB32_Premultiplied);
        result.fill(Qt::transparent);
        QPainter painter(&result);
        painter.setRenderHints(QPainter::Antialiasing | QPainter::SmoothPixmapTransform);
        painter.scale(unit, unit);
        painter.setBrush(Qt::white);
        painter.setPen(QPen(QColor(149, 160, 151, 112), 1.8));
        painter.drawRoundedRect(QRectF(8.8, 8.8, 110.4, 110.4), 24, 24);

        const int margin = qMax(1, qRound(canvas * 0.02));
        const QRect crop = ink.marginsAdded(QMargins(margin, margin, margin, margin)) & image.rect();
        const QSizeF content = QSizeF(crop.size()).scaled(74, 74, Qt::KeepAspectRatio);
        const QRectF target(64 - content.width() / 2, 64 - content.height() / 2, content.width(), content.height());
        painter.drawImage(target, image, crop);
        return result;
    }

private:
    static QRect visibleBounds(const QImage &image, int threshold, int *area = nullptr) {
        int left = image.width(), top = image.height(), right = -1, bottom = -1, count = 0;
        for (int y = 0; y < image.height(); ++y) {
            const auto *line = reinterpret_cast<const QRgb *>(image.constScanLine(y));
            for (int x = 0; x < image.width(); ++x) {
                if (qAlpha(line[x]) < threshold)
                    continue;
                left = qMin(left, x);
                top = qMin(top, y);
                right = qMax(right, x);
                bottom = qMax(bottom, y);
                ++count;
            }
        }
        if (area)
            *area = count;
        return count ? QRect(QPoint(left, top), QPoint(right, bottom)) : QRect();
    }

    static bool matchesColloidPlate(const QImage &image) {
        if (image.width() != image.height())
            return false;
        const QImage probe = image.scaled(128, 128, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        int area = 0;
        const QRect bounds = visibleBounds(probe, 208, &area);
        // Colloid plates occupy about 112 of 128 pixels, with four cut-away corners.
        if (qAbs(bounds.left() - 8) > 4 || qAbs(bounds.top() - 8) > 4
            || qAbs(bounds.right() - 119) > 4 || qAbs(bounds.bottom() - 119) > 4
            || area < .88 * bounds.width() * bounds.height())
            return false;

        for (const QPoint corner : {bounds.topLeft() + QPoint(4, 4), bounds.topRight() + QPoint(-4, 4),
                                   bounds.bottomLeft() + QPoint(4, -4), bounds.bottomRight() + QPoint(-4, -4)}) {
            if (qAlpha(probe.pixel(corner)) >= 112)
                return false;
        }
        return true;
    }
};
