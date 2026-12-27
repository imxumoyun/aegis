import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Jarvis (~/.local/share/jarvis) in the bar. State comes from the files Jarvis
// writes; every action goes through the `jarvis` command.
BarWidget {
  id: root
  moduleName: "xumoyun.jarvis"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  readonly property string home: Quickshell.env("HOME")
  Commons.WatchedFile { id: stateFile; path: root.home + "/.local/state/jarvis/state.json" }
  Commons.WatchedFile { id: uiFile; path: root.home + "/.config/jarvis/ui.json" }
  Commons.WatchedFile { id: keyFile; path: root.home + "/.local/state/jarvis/key-status.json" }

  // Gemini key: ok | quota | invalid | missing | network (written by Jarvis and keytool.py, never the key itself)
  readonly property var keyState: {
    try { return JSON.parse(keyFile.text || "{}") } catch (e) { return ({}) }
  }
  readonly property string keyStatus: String(keyState.status || "missing").replace(/[^a-z]/g, "")
  readonly property string keyHint: String(keyState.hint || "").replace(/[^A-Za-z0-9._…-]/g, "").slice(-5)
  readonly property bool keyProblem: keyStatus !== "ok" && keyStatus !== "network"

  readonly property string phase: {
    try { return String(JSON.parse(stateFile.text || "{}").phase || "off") } catch (e) { return "off" }
  }
  readonly property bool overlayShown: {
    try { return JSON.parse(uiFile.text || "{}").overlay !== false } catch (e) { return true }
  }
  // Flipped right away on click so the switch moves at once; the state file confirms it.
  property bool pendingPower: false
  property bool pendingTarget: false
  readonly property bool running: pendingPower ? pendingTarget : phase !== "off"
  onPhaseChanged: pendingPower = false
  readonly property bool talking: phase === "connecting" || phase === "listening" || phase === "speaking" || phase === "working"
  readonly property string statusKey: !running ? "off" : (talking ? "active" : "idle")

  property bool popupOpen: false
  function close() { popupOpen = false }
  function jarvis(args) { root.bar.run("jarvis " + args) }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.running ? "󱌈" : "󱌊"
    active: root.talking || (root.running && root.keyProblem)
    opacity: root.running ? 1 : 0.5
    tooltipText: strings.t("tooltip." + root.statusKey)
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) { if (root.running) root.jarvis(root.talking ? "end" : "talk") }
      else root.popupOpen = !root.popupOpen
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(270))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(8)

      Column {
        width: parent.width
        spacing: Style.space(2)
        Text {
          textFormat: Text.PlainText
          text: strings.t("title")
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.subtitle
          font.bold: true
        }
        Text {
          textFormat: Text.PlainText
          text: strings.t("status." + root.statusKey)
          color: root.talking ? Commons.Color.accent : Util.alpha(Commons.Color.popups.text, 0.6)
          font.family: Style.font.family
          font.pixelSize: Style.font.body
        }
      }

      PanelSeparator { width: parent.width }

      Repeater {
        model: [
          { key: "row.power", on: root.running, enabled: true, act: "power" },
          { key: "row.overlay", on: root.overlayShown, enabled: true, act: "overlay" }
        ]
        delegate: Item {
          required property var modelData
          width: column.width
          height: Math.max(rowLabel.implicitHeight, sw.implicitHeight)
          Text {
            id: rowLabel
            textFormat: Text.PlainText
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            text: strings.t(modelData.key)
            color: Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Style.font.body
          }
          ToggleSwitch {
            id: sw
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            checked: modelData.on
            onToggled: {
              if (modelData.act === "power") {
                root.pendingTarget = !root.running
                root.pendingPower = true
                root.jarvis(root.pendingTarget ? "start" : "stop")
              } else {
                root.jarvis("overlay " + (root.overlayShown ? "hide" : "show"))
              }
            }
          }
        }
      }

      PanelSeparator { width: parent.width }

      // ---- Gemini API key
      Column {
        width: parent.width
        spacing: Style.space(2)
        Text {
          textFormat: Text.PlainText
          text: strings.t("key.title")
          color: Util.alpha(Commons.Color.popups.text, 0.6)
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
        }
        Text {
          textFormat: Text.PlainText
          width: parent.width
          wrapMode: Text.WordWrap
          text: strings.t("key." + root.keyStatus).arg(root.keyHint)
          color: root.keyProblem ? Commons.Color.urgent : Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
        }
      }
      Button {
        width: parent.width
        text: strings.t("action.keyPage")
        iconText: "󰖟"
        onClicked: { root.jarvis("key-page"); root.close() }
      }
      Button {
        width: parent.width
        text: strings.t("action.pasteKey")
        iconText: "󰆒"
        tooltipText: strings.t("action.pasteKeyHint")
        onClicked: { root.jarvis("set-key"); root.close() }
      }

      PanelSeparator { width: parent.width }

      Button {
        width: parent.width
        text: strings.t(root.talking ? "action.end" : "action.talk")
        iconText: root.talking ? "󰅖" : "󰍬"
        enabled: root.running
        opacity: enabled ? 1 : 0.5
        onClicked: { root.jarvis(root.talking ? "end" : "talk"); root.close() }
      }
      Button {
        width: parent.width
        text: strings.t("action.log")
        iconText: "󰦪"
        onClicked: { root.bar.run("xdg-terminal-exec -e jarvis log"); root.close() }
      }
    }
  }
}
