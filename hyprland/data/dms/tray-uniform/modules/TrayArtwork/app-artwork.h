#pragma once

#include <QImageReader>
#include <QPainter>
#include <QPainterPath>
#include <QQuickImageProvider>
#include <QUrl>

class AppArtworkProvider : public QQuickImageProvider {
public:
    AppArtworkProvider() : QQuickImageProvider(Image) {}

    static QUrl sourceUrl(const QString &id) {
        return QUrl::fromEncoded(QByteArray::fromBase64(id.toLatin1(), QByteArray::Base64UrlEncoding));
    }

    static bool isColloidThemeIcon(const QUrl &source) {
        const auto parts = source.path().split(u'/');
        for (qsizetype index = 1; index < parts.size(); ++index) {
            if ((parts[index - 1] == "icons" || parts[index - 1] == ".icons")
                && (parts[index] == "Colloid" || parts[index].startsWith("Colloid-")))
                return true;
        }
        return false;
    }

    QImage requestImage(const QString &id, QSize *size, const QSize &requestedSize) override {
        const QUrl source = sourceUrl(id);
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
        if (ink.isNull())
            return image;

        const int margin = qRound(canvas / 16.0);
        const QRect targetPlate(margin, margin, canvas - 2 * margin, canvas - 2 * margin);
        const QRect sourcePlate = visibleBounds(image, 208);
        const Plate plate = detectPlate(image);
        const bool themed = isColloidThemeIcon(source);
        if (plate == Plate::Rounded && sourcePlate == targetPlate)
            return image;

        const qreal unit = canvas / 128.0;
        QImage result(canvas, canvas, QImage::Format_ARGB32_Premultiplied);
        result.fill(Qt::transparent);
        QPainter painter(&result);
        painter.setRenderHints(QPainter::Antialiasing | QPainter::SmoothPixmapTransform);
        if (plate != Plate::None || (!themed && hasRegularSilhouette(image, sourcePlate))) {
            const QSize body = themed ? targetPlate.size()
                                      : sourcePlate.size().scaled(targetPlate.size(), Qt::KeepAspectRatio);
            const QRect frame(QPoint((canvas - body.width()) / 2, (canvas - body.height()) / 2), body);
            const qreal scaleX = qreal(frame.width()) / sourcePlate.width();
            const qreal scaleY = qreal(frame.height()) / sourcePlate.height();
            const QRectF target(frame.x() - sourcePlate.x() * scaleX,
                                frame.y() - sourcePlate.y() * scaleY,
                                image.width() * scaleX, image.height() * scaleY);
            if (themed && plate == Plate::Square) {
                QPainterPath clip;
                clip.addRoundedRect(targetPlate, 24 * unit, 24 * unit);
                painter.setClipPath(clip);
            }
            painter.drawImage(target, image);
            painter.end();
            return alignRasterBounds(result, frame);
        }

        painter.setPen(Qt::NoPen);
        painter.setBrush(Qt::white);
        painter.drawRoundedRect(targetPlate, 24 * unit, 24 * unit);
        const qreal rimInset = .9 * unit;
        painter.setBrush(Qt::NoBrush);
        painter.setPen(QPen(QColor(149, 160, 151, 112), 2 * rimInset));
        painter.drawRoundedRect(QRectF(targetPlate).adjusted(rimInset, rimInset, -rimInset, -rimInset),
                                24 * unit - rimInset, 24 * unit - rimInset);
        painter.scale(unit, unit);

        const int contentMargin = qMax(1, qRound(canvas * 0.02));
        const QRect crop = ink.marginsAdded(QMargins(contentMargin, contentMargin, contentMargin, contentMargin)) & image.rect();
        const QSizeF content = QSizeF(crop.size()).scaled(74, 74, Qt::KeepAspectRatio);
        const QRectF target(64 - content.width() / 2, 64 - content.height() / 2, content.width(), content.height());
        painter.drawImage(target, image, crop);
        return result;
    }

private:
    enum class Plate { None, Rounded, Square };

    static QImage alignRasterBounds(const QImage &image, const QRect &target) {
        const QRect bounds = visibleBounds(image, 208);
        if (bounds == target || bounds.isNull())
            return image;

        // Interpolation can move a plate edge across the opacity threshold by a pixel.
        const QImage body = image.copy(bounds).scaled(target.size(), Qt::IgnoreAspectRatio, Qt::FastTransformation);
        QImage result(image.size(), QImage::Format_ARGB32_Premultiplied);
        result.fill(Qt::transparent);
        QPainter(&result).drawImage(target.topLeft(), body);
        return result;
    }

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

    static bool hasRegularSilhouette(const QImage &image, const QRect &bounds) {
        if (bounds.isEmpty())
            return false;

        // Normalize the alpha mask for comparison so a filled ellipse or
        // rectangle has the same weight regardless of its aspect ratio.
        constexpr int side = 64;
        const QImage mask = image.copy(bounds).scaled(side, side, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        const auto opaqueAt = [&mask](int x, int y) { return qAlpha(mask.pixel(x, y)) >= 208; };
        int area = 0, horizontalDifference = 0, verticalDifference = 0;
        for (int y = 0; y < side; ++y) {
            for (int x = 0; x < side; ++x) {
                const bool opaque = opaqueAt(x, y);
                area += opaque;
                horizontalDifference += opaque != opaqueAt(side - x - 1, y);
                verticalDifference += opaque != opaqueAt(x, side - y - 1);
            }
        }
        return area >= .60 * side * side
            && horizontalDifference <= .08 * side * side && verticalDifference <= .08 * side * side;
    }

    static Plate detectPlate(const QImage &image) {
        if (image.width() != image.height())
            return Plate::None;
        const QImage probe = image.scaled(128, 128, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
        int area = 0;
        const QRect bounds = visibleBounds(probe, 208, &area);
        // A plate fills most of a square. Existing rounded corners stay intact.
        if (bounds.width() < 64 || qAbs(bounds.width() - bounds.height()) > 4
            || area < .88 * bounds.width() * bounds.height())
            return Plate::None;

        const int inset = qRound(bounds.width() * 4.0 / 112);
        int transparentCorners = 0, opaqueCorners = 0;
        for (const QPoint corner : {bounds.topLeft() + QPoint(inset, inset), bounds.topRight() + QPoint(-inset, inset),
                                   bounds.bottomLeft() + QPoint(inset, -inset), bounds.bottomRight() + QPoint(-inset, -inset)}) {
            const int alpha = qAlpha(probe.pixel(corner));
            transparentCorners += alpha < 112;
            opaqueCorners += alpha >= 208;
        }
        if (transparentCorners == 4)
            return Plate::Rounded;
        if (opaqueCorners == 4 && area >= .98 * bounds.width() * bounds.height())
            return Plate::Square;
        return Plate::None;
    }
};
