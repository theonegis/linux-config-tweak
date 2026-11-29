#include <QApplication>
#include <QDialog>
#include <QPushButton>
#include <QTimer>
#include <QVBoxLayout>

int main(int argc, char **argv) {
    QApplication app(argc, argv);
    const auto arguments = app.arguments();
    app.setDesktopFileName(arguments.value(1, "nwc-qt-dialog-probe"));

    QWidget parent;
    parent.setWindowTitle("nwc-qt-main");
    parent.resize(440, 280);
    parent.show();

    QDialog dialog(&parent);
    dialog.setWindowTitle("nwc-qt-dialog");
    dialog.resize(260, 140);
    dialog.setModal(true);
    QVBoxLayout layout(&dialog);
    QPushButton close("Close", &dialog);
    layout.addWidget(&close);
    QObject::connect(&close, &QPushButton::clicked, &app, &QApplication::quit);
    QTimer::singleShot(180, &dialog, [&dialog] { dialog.show(); });
    return app.exec();
}
