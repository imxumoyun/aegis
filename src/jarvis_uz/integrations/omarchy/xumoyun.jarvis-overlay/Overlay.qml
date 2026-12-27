import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Jarvis on screen: a card at the bottom centre that appears while Jarvis
// (~/.local/share/jarvis/jarvis.py) is in a conversation. Jarvis writes its
// state to ~/.local/state/jarvis/state.json; this only reads it.
Item {
  id: root

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Commons.WatchedFile {
    id: stateFile
    path: Quickshell.env("HOME") + "/.local/state/jarvis/state.json"
  }

  Commons.WatchedFile {
    id: uiFile
    path: Quickshell.env("HOME") + "/.config/jarvis/ui.json"
  }
  // The bar widget's "show on screen" switch writes {"overlay": false} here.
  readonly property bool enabledByUser: {
    try { return JSON.parse(uiFile.text || "{}").overlay !== false } catch (e) { return true }
  }

  readonly property var jstate: {
    try { return JSON.parse(stateFile.text || "{}") } catch (e) { return ({}) }
  }
  readonly property string phase: String(jstate.phase || "idle")
  readonly property real level: Math.max(0, Math.min(1, Number(jstate.level) || 0))
  readonly property string userText: tail(String(jstate.user || ""), 140)
  readonly property string jarvisText: tail(String(jstate.jarvis || ""), 220)
  readonly property string toolName: String(jstate.tool || "").replace(/[^a-z_]/g, "")
  readonly property bool active: enabledByUser && (phase === "connecting" || phase === "listening" || phase === "speaking" || phase === "working")

  readonly property color tint: phase === "working" ? Commons.Color.warning : Commons.Color.accent
  readonly property int pad: Style.space(16)
  readonly property int orbSize: Style.space(46)
  readonly property int maxTextWidth: Style.space(420)
  // Fit the card to its longest line, up to maxTextWidth (then the text wraps).
  readonly property int textWidth: Math.min(root.maxTextWidth, Math.ceil(Math.max(
    statusLabel.implicitWidth,
    userLabel.visible ? userLabel.implicitWidth : 0,
    jarvisLabel.visible ? jarvisLabel.implicitWidth : 0)) + 2)

  function tail(s, n) {
    s = s.trim()
    return s.length > n ? "…" + s.slice(s.length - n).replace(/^\S*\s/, "") : s
  }

  readonly property string statusText: {
    if (phase === "working" && toolName !== "") {
      var t = strings.t("tool." + toolName)
      return t === "tool." + toolName ? strings.t("phase.working") : t
    }
    return strings.t("phase." + phase)
  }

  // Keep the card up a moment after the conversation ends so it doesn't blink.
  property bool shown: false
  onActiveChanged: {
    if (active) { hideTimer.stop(); shown = true }
    else hideTimer.restart()
  }
  Component.onCompleted: if (active) shown = true
  Timer { id: hideTimer; interval: 700; onTriggered: root.shown = false }

  // Slow breathing while nothing is heard, so the orb looks alive.
  property real breath: 0
  SequentialAnimation on breath {
    running: root.shown && (root.phase === "listening" || root.phase === "connecting")
    loops: Animation.Infinite
    NumberAnimation { to: 1; duration: Style.duration(1100); easing.type: Easing.InOutSine }
    NumberAnimation { to: 0; duration: Style.duration(1100); easing.type: Easing.InOutSine }
  }

  OverlayWindow {
    id: panel
    shown: root.shown
    shownKeyboardFocus: WlrKeyboardFocus.None
    WlrLayershell.namespace: "jarvis-overlay"
    // Only the card takes clicks (for its close button); the rest of the screen stays clickable.
    mask: Region { item: card }

    BorderSurface {
      id: card
      width: card.borderLeft + root.pad + root.orbSize + root.pad + textCol.width + root.pad + Style.space(14) + card.borderRight
      height: card.borderTop + root.pad + Math.max(root.orbSize, textCol.implicitHeight) + root.pad + card.borderBottom
      anchors.horizontalCenter: parent.horizontalCenter
      anchors.bottom: parent.bottom
      anchors.bottomMargin: Style.space(150)
      color: Util.alpha(Commons.Color.background, 0.95)
      borderSpec: Border.surfaceSpec("popups", "border", root.tint, Math.max(1, Style.space(2)))
      radius: Style.cornerRadius
      opacity: root.active ? 1 : 0
      scale: root.active ? 1 : 0.97
      Behavior on opacity { NumberAnimation { duration: Style.duration(root.active ? 180 : 120); easing.type: Easing.OutCubic } }
      Behavior on scale { NumberAnimation { duration: Style.duration(180); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut } }
      Behavior on width { NumberAnimation { duration: Style.duration(160); easing.type: Easing.OutCubic } }
      Behavior on height { NumberAnimation { duration: Style.duration(160); easing.type: Easing.OutCubic } }

      // ---- orb
      Item {
        id: orb
        width: root.orbSize
        height: root.orbSize
        x: card.borderLeft + root.pad
        anchors.verticalCenter: parent.verticalCenter

        // outer halo follows the voice
        Rectangle {
          anchors.centerIn: parent
          width: parent.width; height: width; radius: width / 2
          color: Util.alpha(root.tint, 0.18)
          scale: 0.75 + root.level * 0.55 + root.breath * 0.12
          Behavior on scale { NumberAnimation { duration: Style.duration(90); easing.type: Easing.OutCubic } }
        }
        Rectangle {
          anchors.centerIn: parent
          width: parent.width * 0.62; height: width; radius: width / 2
          color: Util.alpha(root.tint, 0.35)
          scale: 0.85 + root.level * 0.35 + root.breath * 0.06
          Behavior on scale { NumberAnimation { duration: Style.duration(70); easing.type: Easing.OutCubic } }
        }
        Rectangle {
          anchors.centerIn: parent
          width: parent.width * 0.36; height: width; radius: width / 2
          color: root.tint
        }
        // spinner while a tool runs
        Item {
          anchors.fill: parent
          visible: root.phase === "working"
          RotationAnimation on rotation {
            running: root.shown && root.phase === "working"
            from: 0; to: 360; loops: Animation.Infinite; duration: 900
          }
          Repeater {
            model: 3
            Rectangle {
              required property int index
              width: root.orbSize * 0.14; height: width; radius: width / 2
              color: root.tint
              x: root.orbSize / 2 - width / 2 + Math.cos(index * 2.094) * root.orbSize * 0.42
              y: root.orbSize / 2 - height / 2 + Math.sin(index * 2.094) * root.orbSize * 0.42
            }
          }
        }
      }

      // ---- close: ends the conversation (jarvis end)
      Text {
        id: closeButton
        textFormat: Text.PlainText
        text: "󰅖"
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: card.borderTop + Style.space(8)
        anchors.rightMargin: card.borderRight + Style.space(8)
        color: closeArea.containsMouse ? Commons.Color.popups.text : Util.alpha(Commons.Color.popups.text, 0.45)
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        MouseArea {
          id: closeArea
          anchors.fill: parent
          anchors.margins: -Style.space(6)
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: Quickshell.execDetached(["jarvis", "end"])
        }
      }

      // ---- text
      Column {
        id: textCol
        x: orb.x + root.orbSize + root.pad
        anchors.verticalCenter: parent.verticalCenter
        width: root.textWidth
        spacing: Style.space(4)

        Text {
          id: statusLabel
          textFormat: Text.PlainText
          text: "Jarvis · " + root.statusText
          color: root.tint
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          font.bold: true
        }
        Text {
          id: userLabel
          textFormat: Text.PlainText
          visible: root.userText !== ""
          width: parent.width
          text: root.userText
          color: Util.alpha(Commons.Color.popups.text, 0.6)
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          font.italic: true
          wrapMode: Text.WordWrap
          maximumLineCount: 2
          elide: Text.ElideRight
        }
        Text {
          id: jarvisLabel
          textFormat: Text.PlainText
          visible: root.jarvisText !== ""
          width: parent.width
          text: root.jarvisText
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.subtitle
          wrapMode: Text.WordWrap
          maximumLineCount: 3
          elide: Text.ElideRight
        }
      }
    }
  }
}
