# SPDX-License-Identifier: GPL-2.0-or-later
# LION 修改版 (LION modified) settings panel for NVDA
# 本文件基于 LION 的 lionGui.py（作者 hwf1324 等）修改，
# 增加外部 PaddleOCR 服务、内置 RapidOCR、多选区识别与高级参数对话框相关设置，
# 遵循 GNU GPL v2 或更高版本发布。
#
# Copyright (C) 2025-2026 LION contributors
# Copyright (C) 2026 xiaoshunxing — 外部服务接入、内置 RapidOCR、多选区识别、排队朗读

import threading

import addonHandler
import config
import gui
import ui
from gui import guiHelper
from gui import nvdaControls
import wx

addonHandler.initTranslation()

from . import regions as regionModel  # noqa: E402
from .builtinParams import dumpAdvanced, loadAdvanced, summary  # noqa: E402
from .ocrClient import (  # noqa: E402
	BACKENDS,
	DEFAULT_MODEL,
	DEFAULT_MODEL_CHOICES,
	HttpOcrClient,
	normalizeBackend,
	normalizeServiceBase,
	rapidOcrInfo,
)

#: 与 __init__.py 保持一致
CONFIG_SECTION = "LION-modified"

#: "测试连接/获取模型列表"用的超时上限：避免在设置对话框里长时间阻塞 NVDA 主线程
TEST_CONNECTION_TIMEOUT = 2.5

#: 识别较慢的端点：设置面板里对它跳过"发小图识别"这一步（否则几乎必然超时）
SLOW_ENDPOINT_SUFFIX = "/layout-parsing"

#: 区域编辑对话框里裁剪百分比的取值范围
CROP_MIN = 0
CROP_MAX = 100

#: 去重策略在界面上的说明（顺序与 regionModel.DEDUP_MODES 一致）
DEDUP_LABELS = {
	"classic": _("Classic (similarity)"),
	"commit": _("Read once when stable"),
	"incremental": _("Read as it grows"),
	"off": _("Off (every change)"),
}

#: 识别方式：显示名与下拉框顺序（顺序与 ocrClient.BACKENDS 一致）。
BACKEND_LABELS = {
	"service": _("External PaddleOCR"),
	"builtin": _("Built-in RapidOCR"),
}

#: 识别方式后面的说明，随下拉框选择变化。
BACKEND_DESCRIPTIONS = {
	"service": _("Connects to a separately running PaddleOCR service."),
	"builtin": _("Calls the RapidOCR add-on inside NVDA; works fully offline."),
}

#: 内置 RapidOCR 的状态与下一步提示（按可用性分别显示）。
BUILTIN_NOT_DETECTED = _("Not detected.")
BUILTIN_READY = _("Ready (detection: %(det)s; recognition: %(rec)s).")
BUILTIN_STATUS_BROKEN = _("Unable to read the RapidOCR status.")
BUILTIN_STATUS_DISABLED = _("RapidOCR is disabled in its settings.")
BUILTIN_STATUS_NO_MODELS = _("Not ready: no usable detection or recognition model.")
BUILTIN_STATUS_READING = _("Reading status...")
BUILTIN_STATUS_FAILED = _("Failed to read the RapidOCR status: %s")

#: 模型与语言属于 RapidOCR 自己的设置，本插件不重复管理。
BUILTIN_SETTINGS_HINT = _("Change the models and language in Settings → RapidOCR.")
BUILTIN_HINT_INSTALL = _(
	"Install and enable the rapidocr-nvda add-on to use built-in OCR."
)
BUILTIN_HINT_ENABLE = _("Enable the service in Settings → RapidOCR.")
BUILTIN_HINT_MODELS = _("Import or select models in Settings → RapidOCR.")
BUILTIN_HINT_LOG = _("Check the NVDA log for details.")

#: 外部服务测试结果的初始占位。
NOT_TESTED = _("Not tested yet.")

#: 关键控件的提示文本；分数与检测边长随识别方式切换。
BACKEND_TOOLTIP = _(
	"External PaddleOCR sends screenshots to the configured service; "
	"Built-in RapidOCR runs inside NVDA without network access."
)
SCORE_TOOLTIPS = {
	"service": _("PaddleOCR parameter textRecScoreThresh: lines below this score are dropped."),
	"builtin": _("RapidOCR parameter Global.text_score: lines below this score are dropped."),
}
DET_TOOLTIPS = {
	"service": _("PaddleOCR parameter textDetLimitSideLen: 0 uses the service default."),
	"builtin": _("RapidOCR parameter Det.limit_side_len: 0 uses the official default (736)."),
}
TEST_TOOLTIP = _("Test the external PaddleOCR service and fetch its model list.")
REFRESH_TOOLTIP = _("Read the built-in RapidOCR status and current models again.")
REFRESH_LABEL = _("&Refresh status")
TIMEOUT_TOOLTIP = _("Maximum time to wait for one OCR request.")
ADVANCED_TOOLTIP = _("Edit the optional parameters passed to RapidOCR.")
DEDUP_TOOLTIP = _(
	"Choose how repeated text is handled. Classic compares text similarity; "
	"commit reads once when stable; incremental reads as it grows; "
	"off reads every change."
)
THRESHOLD_TOOLTIP = _(
	"Only used by the classic strategy: text is read when similarity is below "
	"this threshold. Lower values are stricter."
)


def _namedGroup(parent, parentHelper, label: str):
	"""创建一个命名分组：NVDA 会把 StaticBox 的 label 播报为分组名。"""
	boxSizer = wx.StaticBoxSizer(wx.VERTICAL, parent, label=label)
	group = guiHelper.BoxSizerHelper(parent, sizer=boxSizer)
	parentHelper.addItem(group)
	# wx.Sizer 没有 GetContainingSizer()；把真正持有此分组的容器 sizer
	# 记在分组上，供 _setGroupVisible() 整项 Show/Hide 使用。
	group.containerSizer = parentHelper.sizer
	# 直接 addItem 的控件必须以 StaticBox 为父窗口；用面板会让 wx 把控件
	# 排到分组外（曾导致“排队朗读”叠到内置状态提示上）。
	group.staticBox = boxSizer.GetStaticBox()
	return group


def _setGroupVisible(group, visible: bool) -> None:
	"""显示/隐藏一个命名分组（连同 StaticBox 标题与全部控件）。

	识别方式切换时只保留当前后端的设置分组：未选中的分组必须真正隐藏，
	而不是仅禁用控件，否则读屏用户仍会碰到一整块灰色控件和分组标题。
	"""
	sizer = getattr(group, "sizer", None)
	if sizer is None:
		return
	container = getattr(group, "containerSizer", None)
	if container is not None:
		# 直接隐藏父 sizer 中的这一项：ShowItems(False) 会留下约 24px 的空白，
		# 而 containerSizer.Show(subSizer, False) 能真正折叠。
		container.Show(sizer, visible)
	else:  # 兜底：没有父 sizer 时逐项隐藏
		staticBox = sizer.GetStaticBox() if hasattr(sizer, "GetStaticBox") else None
		if visible:
			if staticBox is not None:
				staticBox.Show(True)
			sizer.ShowItems(True)
		else:
			sizer.ShowItems(False)
			if staticBox is not None:
				staticBox.Show(False)
	sizer.Layout()


def _selectedModelNames(info) -> tuple:
	"""返回当前检测/识别模型名（优先引擎状态，未加载时用模型库补位）。"""
	selection = info.get("selection") or {}
	det = str(selection.get("det") or "")
	rec = str(selection.get("rec") or "")
	if not det or not rec:
		for model in info.get("models") or ():
			if not isinstance(model, dict) or not model.get("usable"):
				continue
			name = model.get("displayName") or model.get("key") or model.get("id") or ""
			if model.get("task") == "det" and not det:
				det = str(name)
			elif model.get("task") == "rec" and not rec:
				rec = str(name)
	return det or "-", rec or "-"


def _builtinState(info) -> tuple:
	"""把 ``rapidOcrInfo()`` 的结果映射为 ``(state, 状态行, 下一步提示)``。

	state 取值：``missing`` / ``broken`` / ``disabled`` / ``no_models`` / ``ready``。
	面板据此只显示有意义的提示、按钮与摘要。
	"""
	if not info or not info.get("installed"):
		return "missing", BUILTIN_NOT_DETECTED, BUILTIN_HINT_INSTALL
	if not info.get("statusOk", True):
		return "broken", BUILTIN_STATUS_BROKEN, BUILTIN_HINT_LOG
	if not info.get("enabled"):
		return "disabled", BUILTIN_STATUS_DISABLED, BUILTIN_HINT_ENABLE
	if not (info.get("available") or info.get("ready")):
		return "no_models", BUILTIN_STATUS_NO_MODELS, BUILTIN_HINT_MODELS
	det, rec = _selectedModelNames(info)
	return "ready", BUILTIN_READY % {"det": det, "rec": rec}, BUILTIN_SETTINGS_HINT


def loadPanelRegions() -> list:
	"""读取区域列表供面板使用；空配置时给一个默认区域，保证列表里始终能编辑。"""
	regions = regionModel.loadFromJson(config.conf[CONFIG_SECTION].get("regions", ""))
	if regions:
		return regions
	return [regionModel.normalizeRegion(regionModel.DEFAULT_REGION, 0)]


def nextRegionId(regions) -> int:
	"""给新区域分配一个没被占用的 id。"""
	used = {region["id"] for region in regions}
	candidate = max(used) + 1 if used else 1
	while candidate in used:
		candidate += 1
	return candidate


class RegionEditDialog(gui.settingsDialogs.SettingsDialog):
	"""添加/编辑一个识别区域。

	表单分成三个命名分组（基本 / 裁剪区域 / 去重），每个输入控件都有前置
	StaticText 标签；校验逻辑与 3.3.8 完全一致。
	"""

	title = _("OCR region")

	def __init__(self, parent, region: dict, index: int = 0):
		self._region = regionModel.normalizeRegion(region, index)
		self._index = index
		super().__init__(parent, resizeable=False, buttons={wx.OK, wx.CANCEL})

	def _group(self, parentHelper, label: str):
		return _namedGroup(self, parentHelper, label)

	def makeSettings(self, settingsSizer: wx.BoxSizer):
		helper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)

		# ---------------------------------------------------- 基本
		basicGroup = self._group(helper, _("Basic"))
		self.nameEdit = basicGroup.addLabeledControl(_("&Name:"), wx.TextCtrl)
		self.nameEdit.SetValue(self._region["name"] or regionModel.defaultName(self._region, self._index))

		self.targetList = basicGroup.addLabeledControl(
			_("&Target:"),
			wx.Choice,
			choices=[_(regionModel.TARGET_LABELS[target]) for target in regionModel.TARGETS],
		)
		self.targetList.SetSelection(regionModel.TARGETS.index(self._region["target"]))

		# ---------------------------------------------------- 裁剪区域
		cropGroup = self._group(helper, _("Crop area"))
		#: (键, 控件) 顺序与 TARGETS 之外的裁剪键一致
		self.cropEdits = {}
		for key, label in (
			("cropUp", _("Crop &above (%):")),
			("cropDown", _("Crop &below (%):")),
			("cropLeft", _("Crop &left (%):")),
			("cropRight", _("Crop &right (%):")),
		):
			self.cropEdits[key] = cropGroup.addLabeledControl(
				label,
				nvdaControls.SelectOnFocusSpinCtrl,
				min=CROP_MIN,
				max=CROP_MAX,
				initial=int(self._region[key]),
			)

		# ---------------------------------------------------- 去重
		dedupGroup = self._group(helper, _("De-duplication"))
		self.dedupList = dedupGroup.addLabeledControl(
			_("De&duplication:"),
			wx.Choice,
			choices=[DEDUP_LABELS[mode] for mode in regionModel.DEDUP_MODES],
		)
		self.dedupList.SetSelection(regionModel.DEDUP_MODES.index(self._region["dedup"]))
		self.dedupList.SetToolTip(DEDUP_TOOLTIP)

		self.dedupHoldEdit = dedupGroup.addLabeledControl(
			_("Stable after (ms):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=regionModel.DEDUP_HOLD_MIN,
			max=regionModel.DEDUP_HOLD_MAX,
			initial=int(self._region["dedupHoldMs"]),
		)

		# 经典相似度阈值（逐区域）：只有 classic 去重使用阈值；
		# 默认“跟随全局默认值”，旧配置与此一致。
		valThreshold = config.conf.getConfigValidation((CONFIG_SECTION, "threshold"))
		self._thresholdMin = int(float(valThreshold.kwargs["min"]) * 100)
		self._thresholdMax = int(float(valThreshold.kwargs["max"]) * 100)
		globalPercent = int(round(float(config.conf[CONFIG_SECTION].get("threshold", 0.5)) * 100))
		override = self._region.get("classicThreshold")
		initialPercent = globalPercent if override is None else int(round(float(override) * 100))
		self.similarityInheritCheckBox = dedupGroup.addItem(
			wx.CheckBox(dedupGroup.staticBox, label=_("Use &global similarity threshold")),
		)
		self.similarityInheritCheckBox.SetValue(override is None)
		self.classicThresholdEdit = dedupGroup.addLabeledControl(
			_("&Text similarity threshold (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=self._thresholdMin,
			max=self._thresholdMax,
			initial=max(self._thresholdMin, min(self._thresholdMax, initialPercent)),
		)
		self.classicThresholdEdit.SetToolTip(THRESHOLD_TOOLTIP)
		self.similarityInheritCheckBox.Bind(wx.EVT_CHECKBOX, self.onThresholdInheritChanged)
		self.dedupList.Bind(wx.EVT_CHOICE, self.onDedupChanged)
		self._updateThresholdControls()
		# 打开后把焦点放到“名称”输入框：与视觉/Tab 顺序一致。
		wx.CallAfter(self.nameEdit.SetFocus)

	def _isClassicDedup(self) -> bool:
		index = self.dedupList.GetSelection()
		return 0 <= index < len(regionModel.DEDUP_MODES) and regionModel.DEDUP_MODES[index] == "classic"

	def _updateThresholdControls(self) -> None:
		"""阈值只对经典去重生效：其它策略时灰显，但保留已填的值。"""
		classic = self._isClassicDedup()
		inherit = bool(self.similarityInheritCheckBox.GetValue())
		self.similarityInheritCheckBox.Enable(classic)
		self.classicThresholdEdit.Enable(classic and not inherit)

	def onThresholdInheritChanged(self, evt: wx.CommandEvent):
		self._updateThresholdControls()
		evt.Skip()

	def onDedupChanged(self, evt: wx.CommandEvent):
		self._updateThresholdControls()
		evt.Skip()

	def onOk(self, evt: wx.CommandEvent):
		# 先校验：左右/上下之和不能超过 100，否则矩形会退化
		crops = {key: control.GetValue() for key, control in self.cropEdits.items()}
		problems = []
		if crops["cropLeft"] + crops["cropRight"] > 100:
			problems.append(_("Left and right crop cannot add up to more than 100%."))
		if crops["cropUp"] + crops["cropDown"] > 100:
			problems.append(_("Top and bottom crop cannot add up to more than 100%."))
		if problems:
			gui.messageBox(
				"\n".join(problems),
				_("Invalid crop values"),
				wx.OK | wx.ICON_ERROR,
				self,
			)
			return
		super().onOk(evt)

	def getRegion(self) -> dict:
		"""把界面上的值收集成一个区域字典。"""
		region = dict(self._region)
		region["name"] = self.nameEdit.GetValue().strip()
		region["target"] = regionModel.TARGETS[self.targetList.GetSelection()]
		for key, control in self.cropEdits.items():
			region[key] = control.GetValue()
		region["dedup"] = regionModel.DEDUP_MODES[self.dedupList.GetSelection()]
		region["dedupHoldMs"] = self.dedupHoldEdit.GetValue()
		region["classicThreshold"] = None
		if not self.similarityInheritCheckBox.GetValue():
			region["classicThreshold"] = self.classicThresholdEdit.GetValue() / 100.0
		return regionModel.normalizeRegion(region, self._index)


class LIONSettingsPanel(gui.settingsDialogs.SettingsPanel):
	title = _("LION modified")
	panelDescription = _("OCR method, backend settings and OCR regions")

	# ------------------------------------------------------------ 构建界面

	def _group(self, parentHelper, label: str):
		"""创建一个命名分组（NVDA 会播报 StaticBox 的 label）。"""
		return _namedGroup(self, parentHelper, label)

	def _makeServiceGroup(self, settingsSizerHelper):
		"""分组 2：外部 PaddleOCR 服务（只在外部方式下显示）。"""
		conf = config.conf[CONFIG_SECTION]
		group = self._group(settingsSizerHelper, _("External PaddleOCR service"))

		self.serviceUrlEdit = group.addLabeledControl(
			_("OCR &service URL:"),
			wx.TextCtrl,
		)
		self.serviceUrlEdit.SetValue(conf["serviceUrl"])

		# 模型/OCR 端点：可编辑组合框。候选项在"测试/获取模型列表"后按服务端实际返回刷新。
		self.modelCombo = group.addLabeledControl(
			_("&Model / endpoint:"),
			wx.ComboBox,
			style=wx.CB_DROPDOWN,
			choices=list(DEFAULT_MODEL_CHOICES),
		)
		self.modelCombo.SetValue(conf["model"] or DEFAULT_MODEL)
		#: 组合框显示值 -> 真正的请求端点（探测到模型列表后刷新）
		self.modelEndpoints = {choice: choice for choice in DEFAULT_MODEL_CHOICES}

		self.serviceTokenEdit = group.addLabeledControl(
			_("Service &token:"),
			wx.TextCtrl,
			style=wx.TE_PASSWORD,
		)
		self.serviceTokenEdit.SetValue(conf["serviceToken"])

		self.testButton = group.addItem(
			wx.Button(group.staticBox, label=_("&Test / get models")),
		)
		self.testButton.SetToolTip(TEST_TOOLTIP)
		self.testButton.Bind(wx.EVT_BUTTON, self.onTestAndDiscover)
		self.testResultText = group.addItem(
			wx.StaticText(group.staticBox, label=NOT_TESTED),
		)

		self.imageFormatList = group.addLabeledControl(
			_("Image &format:"),
			wx.Choice,
			choices=[_("PNG (larger, lossless)"), _("JPEG (smaller, faster)")],
		)
		self.imageFormatList.SetSelection(int(conf["imageFormat"]))

		self.visualizeCheckBox = group.addItem(
			wx.CheckBox(group.staticBox, label=_("Return &visualisation image (slow)")),
		)
		self.visualizeCheckBox.SetValue(bool(conf["visualize"]))
		return group

	def _makeBuiltinGroup(self, settingsSizerHelper):
		"""分组 3：内置 RapidOCR 的状态、刷新与高级参数入口（只在内置方式下显示）。"""
		group = self._group(settingsSizerHelper, _("Built-in RapidOCR"))
		self.builtinStatusText = group.addItem(
			wx.StaticText(group.staticBox, label=""),
		)
		buttonRow = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.refreshButton = buttonRow.addButton(group.staticBox, label=REFRESH_LABEL)
		self.advancedButton = buttonRow.addButton(group.staticBox, label=_("&Advanced..."))
		group.addItem(buttonRow.sizer)
		self.builtinHintText = group.addItem(
			wx.StaticText(group.staticBox, label=""),
		)
		self.builtinSummary = group.addItem(
			wx.StaticText(group.staticBox, label=summary(self._builtinAdvanced)),
		)
		self.refreshButton.SetToolTip(REFRESH_TOOLTIP)
		self.advancedButton.SetToolTip(ADVANCED_TOOLTIP)
		self.refreshButton.Bind(wx.EVT_BUTTON, self.onRefreshBuiltin)
		self.advancedButton.Bind(wx.EVT_BUTTON, self.onAdvanced)
		self._applyBuiltinState(*_builtinState(self._builtinInfo))
		return group

	def _applyBuiltinState(self, state: str, status: str, hint: str) -> None:
		"""按内置状态更新状态行、提示、按钮与摘要的可见性。"""
		self.builtinStatusText.SetLabel(status)
		self.builtinStatusText.Wrap(640)
		self.builtinHintText.SetLabel(hint or "")
		self.builtinHintText.Show(bool(hint))
		if hint:
			self.builtinHintText.Wrap(640)
		installed = state != "missing"
		self.advancedButton.Enable(installed)
		self.builtinSummary.Show(installed)
		parent = self.builtinStatusText.GetParent()
		if parent is not None:
			parent.Layout()

	def makeSettings(self, settingsSizer: wx.BoxSizer):
		settingsSizerHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.regions = loadPanelRegions()
		self.currentRegion = 0
		conf = config.conf[CONFIG_SECTION]
		self._builtinAdvanced = loadAdvanced(conf.get("builtinAdvanced", "{}"))
		self._builtinInfo = rapidOcrInfo()

		# ------------------------------------------------ 1. 识别方式
		methodGroup = self._group(settingsSizerHelper, _("OCR method"))
		self.backendChoice = methodGroup.addLabeledControl(
			_("&Method:"),
			wx.Choice,
			choices=[BACKEND_LABELS[backend] for backend in BACKENDS],
		)
		self.backendChoice.SetSelection(
			BACKENDS.index(normalizeBackend(conf.get("backend", "service")))
		)
		self.backendChoice.SetToolTip(BACKEND_TOOLTIP)
		self.backendChoice.Bind(wx.EVT_CHOICE, self.onBackendChanged)
		self.backendDescription = methodGroup.addItem(
			wx.StaticText(methodGroup.staticBox, label=""),
		)

		# ------------------------------------------------ 2. 外部 PaddleOCR 服务
		self._serviceGroup = self._makeServiceGroup(settingsSizerHelper)

		# ------------------------------------------------ 3. 内置 RapidOCR
		self._builtinGroup = self._makeBuiltinGroup(settingsSizerHelper)

		# ------------------------------------------------ 4. 识别引擎参数
		engineGroup = self._group(settingsSizerHelper, _("OCR engine parameters"))

		valScore = config.conf.getConfigValidation((CONFIG_SECTION, "scoreThresh"))
		self.scoreThreshEdit = engineGroup.addLabeledControl(
			_("Minimum recognition &score (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=int(float(valScore.kwargs["min"]) * 100),
			max=int(float(valScore.kwargs["max"]) * 100),
			initial=int(float(conf["scoreThresh"]) * 100),
		)

		valDetLimit = config.conf.getConfigValidation((CONFIG_SECTION, "detLimitSideLen"))
		self.detLimitEdit = engineGroup.addLabeledControl(
			_("Detection longest side (0 = default):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=int(valDetLimit.kwargs["min"]),
			max=int(valDetLimit.kwargs["max"]),
			initial=int(conf["detLimitSideLen"]),
		)

		valTimeout = config.conf.getConfigValidation((CONFIG_SECTION, "requestTimeout"))
		self.requestTimeoutEdit = engineGroup.addLabeledControl(
			_("Request &timeout (ms):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=int(float(valTimeout.kwargs["min"]) * 1000),
			max=int(float(valTimeout.kwargs["max"]) * 1000),
			initial=int(float(conf["requestTimeout"]) * 1000),
		)
		self.requestTimeoutEdit.SetToolTip(TIMEOUT_TOOLTIP)

		# ------------------------------------------------ 5. 识别区域（多选区）
		self._makeRegionGroup(settingsSizerHelper)

		# ------------------------------------------------ 6. 朗读与过滤
		speechGroup = self._group(settingsSizerHelper, _("Speech and filters"))

		valThreshold = config.conf.getConfigValidation((CONFIG_SECTION, "threshold"))
		self.similarityThresholdEdit = speechGroup.addLabeledControl(
			_("&Default text similarity threshold (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=int(float(valThreshold.kwargs["min"]) * 100),
			max=int(float(valThreshold.kwargs["max"]) * 100),
			initial=int(conf["threshold"] * 100),
		)

		valInterval = config.conf.getConfigValidation((CONFIG_SECTION, "interval"))
		self.intervalEdit = speechGroup.addLabeledControl(
			_("OCR &interval (ms):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=int(float(valInterval.kwargs["min"]) * 1000),
			max=int(float(valInterval.kwargs["max"]) * 1000),
			initial=int(conf["interval"] * 1000),
		)

		self.regexFiltersEdit = speechGroup.addLabeledControl(
			_("Regular expression filters (one per &line):"),
			wx.TextCtrl,
			style=wx.TE_MULTILINE,
			size=(-1, 100),
		)
		self.regexFiltersEdit.SetValue(conf["regexFilters"])
		# 核心：拦截按键钩子，防止回车关闭对话框
		self.regexFiltersEdit.Bind(wx.EVT_CHAR_HOOK, self.onRegexKeyHook)

		self.notifyOnErrorCheckBox = speechGroup.addItem(
			wx.CheckBox(speechGroup.staticBox, label=_("Announce &errors once")),
		)
		self.notifyOnErrorCheckBox.SetValue(bool(conf["notifyOnError"]))

		self.queueSpeechCheckBox = speechGroup.addItem(
			wx.CheckBox(speechGroup.staticBox, label=_("&Queue speech")),
		)
		self.queueSpeechCheckBox.SetValue(bool(conf["queueSpeech"]))

		self.refreshRegionList()
		self._updateBackendUi()

	def _makeRegionGroup(self, settingsSizerHelper) -> None:
		"""分组 5：区域列表、启用/增删/上下移按钮与合并区域截图。"""
		conf = config.conf[CONFIG_SECTION]
		group = self._group(settingsSizerHelper, _("OCR regions"))

		# 列表控件前必须有 StaticText 标签（读屏把它作为列表名）。
		group.addItem(
			wx.StaticText(group.staticBox, label=_("&Region list:")),
		)
		self.regionList = group.addItem(
			nvdaControls.AutoWidthColumnCheckListCtrl(
				group.staticBox,
				style=wx.LC_REPORT | wx.LC_SINGLE_SEL,
				autoSizeColumn="LAST",
				size=(-1, 150),
			),
		)
		self.regionList.InsertColumn(0, _("Region"))
		self.regionList.InsertColumn(1, _("Target"))
		self.regionList.InsertColumn(2, _("Crop"))
		self.regionList.Bind(wx.EVT_CHECKLISTBOX, self.onRegionChecked)
		self.regionList.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.onRegionActivated)

		buttonRow = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.enableAllButton = buttonRow.addButton(group.staticBox, label=_("Enable &all"))
		self.disableAllButton = buttonRow.addButton(group.staticBox, label=_("Disable a&ll"))
		self.addRegionButton = buttonRow.addButton(group.staticBox, label=_("&Add..."))
		self.editRegionButton = buttonRow.addButton(group.staticBox, label=_("&Edit..."))
		self.removeRegionButton = buttonRow.addButton(group.staticBox, label=_("&Remove"))
		self.moveUpButton = buttonRow.addButton(group.staticBox, label=_("Move &up"))
		self.moveDownButton = buttonRow.addButton(group.staticBox, label=_("Move &down"))
		group.addItem(buttonRow.sizer)
		self.enableAllButton.Bind(wx.EVT_BUTTON, self.onEnableAll)
		self.disableAllButton.Bind(wx.EVT_BUTTON, self.onDisableAll)
		self.addRegionButton.Bind(wx.EVT_BUTTON, self.onAddRegion)
		self.editRegionButton.Bind(wx.EVT_BUTTON, self.onEditRegion)
		self.removeRegionButton.Bind(wx.EVT_BUTTON, self.onRemoveRegion)
		self.moveUpButton.Bind(wx.EVT_BUTTON, self.onMoveUp)
		self.moveDownButton.Bind(wx.EVT_BUTTON, self.onMoveDown)

		# 合并区域截图（可选）：把所有启用区域一次抓下来再本地裁剪。
		# 区域彼此离得远时并集很大、单次抓屏更慢，所以默认关闭。
		self.mergeCaptureCheckBox = group.addItem(
			wx.CheckBox(group.staticBox, label=_("Merge region &capture (one screenshot)")),
		)
		self.mergeCaptureCheckBox.SetValue(bool(conf["mergeCapture"]))

	# ------------------------------------------------------------ 识别方式

	def selectedBackend(self) -> str:
		"""下拉框当前选中的识别方式；越界时回退到外部服务。"""
		index = self.backendChoice.GetSelection()
		if 0 <= index < len(BACKENDS):
			return BACKENDS[index]
		return "service"

	def onBackendChanged(self, evt: wx.CommandEvent):
		self._updateBackendUi()
		evt.Skip()

	def _updateBackendUi(self) -> None:
		"""按识别方式切换说明文字，并只显示当前后端的设置分组。"""
		backend = self.selectedBackend()
		self.backendDescription.SetLabel(BACKEND_DESCRIPTIONS[backend])
		self.backendDescription.Wrap(640)
		# 未选中的后端整组隐藏：既减少视觉混乱，也让读屏用户跳过无关控件。
		_setGroupVisible(self._serviceGroup, backend == "service")
		_setGroupVisible(self._builtinGroup, backend == "builtin")
		if getattr(self, "scoreThreshEdit", None) is not None:
			self.scoreThreshEdit.SetToolTip(SCORE_TOOLTIPS[backend])
		if getattr(self, "detLimitEdit", None) is not None:
			self.detLimitEdit.SetToolTip(DET_TOOLTIPS[backend])
		self.Layout()
		parent = self.GetParent()
		if parent is not None:
			parent.Layout()
			fitInside = getattr(parent, "FitInside", None)
			if callable(fitInside):
				fitInside()

	# ------------------------------------------------------------ 高级参数

	def onAdvanced(self, evt: wx.CommandEvent):
		"""打开内置 RapidOCR 的高级参数对话框；确定后刷新摘要。"""
		# 延迟导入：只有真正打开对话框时才加载 wx 控件模块。
		from .advancedDialog import BuiltinAdvancedDialog

		dialog = BuiltinAdvancedDialog(self, self._builtinAdvanced)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._builtinAdvanced = dialog.values
				self.builtinSummary.SetLabel(summary(self._builtinAdvanced))
				self.builtinSummary.GetParent().Layout()
		finally:
			dialog.Destroy()

	# ------------------------------------------------------------ 区域列表

	def refreshRegionList(self, select: int | None = None):
		"""按 `self.regions` 重建列表内容与勾选状态。"""
		self.regionList.DeleteAllItems()
		for index, region in enumerate(self.regions):
			self.regionList.InsertItem(index, regionModel.defaultName(region, index))
			self.regionList.SetItem(index, 1, _(regionModel.TARGET_LABELS[region["target"]]))
			self.regionList.SetItem(
				index,
				2,
				_("top %(up)d left %(left)d right %(right)d bottom %(down)d") % {
					"up": region["cropUp"],
					"left": region["cropLeft"],
					"right": region["cropRight"],
					"down": region["cropDown"],
				},
			)
			self.regionList.CheckItem(index, bool(region["enabled"]))
		if self.regions:
			target = 0 if select is None else max(0, min(select, len(self.regions) - 1))
			self.currentRegion = target
			self.regionList.Select(target)
			self.regionList.Focus(target)
		else:
			self.currentRegion = -1

	def selectedRegionIndex(self) -> int:
		"""当前选中的区域下标；没有有效选择时返回 -1。"""
		index = self.regionList.GetFirstSelected()
		if index == -1:
			return -1
		return index if 0 <= index < len(self.regions) else -1

	def onRegionChecked(self, evt):
		index = getattr(evt, "GetIndex", lambda: None)()
		if index is not None and 0 <= index < len(self.regions):
			# 勾选框状态由控件维护，这里同步到数据模型
			self.regions[index]["enabled"] = bool(self.regionList.IsChecked(index))
			self.currentRegion = index

	def onRegionActivated(self, evt):
		index = getattr(evt, "GetIndex", lambda: None)()
		if index is not None and 0 <= index < len(self.regions):
			self.editRegion(index)

	def onEnableAll(self, evt):
		for region in self.regions:
			region["enabled"] = True
		self.refreshRegionList()

	def onDisableAll(self, evt):
		for region in self.regions:
			region["enabled"] = False
		self.refreshRegionList()

	def onAddRegion(self, evt):
		region = regionModel.normalizeRegion(
			dict(regionModel.DEFAULT_REGION, id=nextRegionId(self.regions)),
			len(self.regions),
		)
		dialog = RegionEditDialog(self, region, len(self.regions))
		if dialog.ShowModal() == wx.ID_OK:
			self.regions.append(dialog.getRegion())
			self.refreshRegionList(len(self.regions) - 1)
		dialog.Destroy()

	def onEditRegion(self, evt):
		self.editRegion(self.selectedRegionIndex())

	def editRegion(self, index: int):
		if index < 0 or index >= len(self.regions):
			ui.message(_("Select a region first."))
			return
		dialog = RegionEditDialog(self, self.regions[index], index)
		if dialog.ShowModal() == wx.ID_OK:
			self.regions[index] = dialog.getRegion()
			self.refreshRegionList(index)
		dialog.Destroy()

	def onRemoveRegion(self, evt):
		index = self.selectedRegionIndex()
		if index < 0:
			ui.message(_("Select a region first."))
			return
		del self.regions[index]
		self.refreshRegionList(min(index, len(self.regions) - 1))

	def onMoveUp(self, evt):
		self.moveRegion(-1)

	def onMoveDown(self, evt):
		self.moveRegion(1)

	def moveRegion(self, delta: int):
		index = self.selectedRegionIndex()
		if index < 0:
			ui.message(_("Select a region first."))
			return
		target = index + delta
		if target < 0 or target >= len(self.regions):
			return
		self.regions[index], self.regions[target] = self.regions[target], self.regions[index]
		self.refreshRegionList(target)

	def getRegions(self) -> list:
		"""保存前把列表里的勾选状态同步进数据模型。"""
		for index, region in enumerate(self.regions):
			region["enabled"] = bool(self.regionList.IsChecked(index))
		return regionModel.normalizeRegions(self.regions)

	# ------------------------------------------- 测试连接 / 获取模型列表

	def currentServiceBase(self) -> str:
		"""读取界面上的服务基址并规范化（未保存时也能用于测试）。"""
		return normalizeServiceBase(self.serviceUrlEdit.GetValue())

	def currentModel(self) -> str:
		"""组合框里的显示值（探测到模型列表后是模型 id）。"""
		return self.modelCombo.GetValue().strip()

	def modelTarget(self, value: str) -> str:
		"""把组合框显示值映射成真正的请求端点；未命中映射时原样返回。"""
		value = (value or "").strip()
		return self.modelEndpoints.get(value, value)

	def setModelChoices(self, models) -> None:
		"""用探测结果刷新组合框候选，同时保留用户当前输入。"""
		current = self.modelCombo.GetValue()
		mapping = {}
		choices = []
		for model in models or []:
			display = (model.get("id") or model.get("endpoint") or "").strip()
			endpoint = (model.get("endpoint") or display).strip()
			if not display or display in mapping:
				continue
			choices.append(display)
			mapping[display] = endpoint
		# 已知的默认端点始终保留，方便用户手选
		for fallback in DEFAULT_MODEL_CHOICES:
			if fallback not in mapping:
				choices.append(fallback)
				mapping[fallback] = fallback
		if not choices:
			return
		self.modelEndpoints = mapping
		self.modelCombo.Clear()
		for choice in choices:
			self.modelCombo.Append(choice)
		if current:
			self.modelCombo.SetValue(current)
		else:
			self.modelCombo.SetValue(choices[0])

	def buildPanelClient(self, timeout: float) -> HttpOcrClient:
		"""按界面上的当前值构造一个探测用客户端。**只能在界面线程调用。**"""
		return HttpOcrClient(
			self.serviceUrlEdit.GetValue().strip(),
			model=self.modelTarget(self.currentModel()),
			token=self.serviceTokenEdit.GetValue().strip(),
			timeout=timeout,
		)

	def onTestAndDiscover(self, event):
		"""外部服务：探活 → 获取模型列表 → 校验令牌 → 快端点识别测试。

		网络探测全部在后台线程执行（每步最多 2.5 秒，最坏约 10 秒），结果用
		``wx.CallAfter`` 回到界面线程；该按钮只属于外部服务分组。
		"""
		base = self.currentServiceBase()
		model = self.modelTarget(self.currentModel())
		if not base and not model.startswith(("http://", "https://")):
			self.setTestResult(_("Invalid service address."), ok=False)
			return
		configuredSeconds = max(1.0, float(self.requestTimeoutEdit.GetValue()) / 1000.0)
		timeout = min(configuredSeconds, TEST_CONNECTION_TIMEOUT)
		client = self.buildPanelClient(timeout)
		if not client.base_url:
			self.setTestResult(_("Invalid service address."), ok=False)
			return
		# 后台线程只使用这里捕获的普通值，绝不能再读取 wx 控件
		request = {
			"url": self.serviceUrlEdit.GetValue().strip(),
			"model": model,
			"token": self.serviceTokenEdit.GetValue().strip(),
			"timeout": timeout,
			"slowEndpoint": client.base_url.rstrip("/").endswith(SLOW_ENDPOINT_SUFFIX),
		}
		self.testButton.Enable(False)
		self.setTestResult(_("Testing..."), ok=None)
		threading.Thread(
			target=self._probeInBackground,
			args=(request,),
			daemon=True,
		).start()

	@staticmethod
	def _makeProbeClient(request: dict) -> HttpOcrClient:
		"""按后台探测捕获到的参数构造客户端（不读取界面控件）。"""
		return HttpOcrClient(
			request["url"],
			model=request["model"],
			token=request["token"],
			timeout=request["timeout"],
		)

	def _probeInBackground(self, request: dict):
		"""后台线程：执行全部网络探测，完成后把结果交回界面线程。"""
		parts = []
		models = []
		ok = False
		try:
			client = self._makeProbeClient(request)
			models, source, error = client.listModels(timeout=TEST_CONNECTION_TIMEOUT)
			if models:
				parts.append(_("Found %d models.") % len(models))
				if source == "openapi":
					parts.append(_("Source: OpenAPI endpoints"))
				else:
					parts.append(_("Source: %s.") % source)
			else:
				connected, detail = client.testConnection(timeout=TEST_CONNECTION_TIMEOUT)
				if not connected:
					# 失败详情来自 ocrClient（已翻译），直接展示
					parts.append(detail)
					wx.CallAfter(self._applyProbeResult, [], parts, False)
					return
				parts.append(
					_("Connected; model list unavailable: %s") % (error or detail)
				)
			# 令牌校验：缺 file 的请求体不会触发推理，对 PaddleOCR-VL 也是毫秒级
			tokenOk, tokenDetail = client.verifyToken(timeout=TEST_CONNECTION_TIMEOUT)
			parts.append(tokenDetail)
			if not tokenOk:
				wx.CallAfter(self._applyProbeResult, models, parts, False)
				return
			# 识别测试：PaddleOCR-VL 较慢，跳过并说明
			if request["slowEndpoint"]:
				parts.append(_("Recognition test skipped (PaddleOCR-VL is slow)."))
				ok = True
			else:
				probe = self._makeProbeClient(request)
				ok, detail = probe.testConnection(sendRequest=True)
				parts.append(detail)
		except Exception as error:  # noqa: BLE001 - 后台线程不能把异常抛到线程外
			parts.append(str(error))
			ok = False
		wx.CallAfter(self._applyProbeResult, models, parts, ok)

	def _applyProbeResult(self, models, parts, ok):
		"""界面线程：刷新模型候选并显示探测结果（允许对话框已关闭）。"""
		try:
			if models:
				self.setModelChoices(models)
			self.testButton.Enable(True)
			self.setTestResult(_("; ").join(parts), ok=ok)
		except RuntimeError:
			# 用户在探测期间关闭了设置对话框：忽略迟到的结果即可
			pass

	def onRefreshBuiltin(self, event):
		"""内置 RapidOCR：后台线程重新读取只读状态与当前模型。"""
		self.refreshButton.Enable(False)
		self.builtinStatusText.SetLabel(BUILTIN_STATUS_READING)
		self.builtinStatusText.Wrap(640)
		self.builtinHintText.Hide()
		self.Layout()
		ui.message(BUILTIN_STATUS_READING)
		threading.Thread(
			target=self._probeBuiltinInBackground,
			daemon=True,
		).start()

	def _probeBuiltinInBackground(self):
		"""后台线程：读取 rapidOcrInfo()，绝不读取 wx 控件。"""
		info = None
		error = ""
		try:
			info = rapidOcrInfo()
		except Exception as exception:  # noqa: BLE001 - 后台线程不能抛异常
			error = str(exception)
		wx.CallAfter(self._applyBuiltinProbeResult, info, error)

	def _applyBuiltinProbeResult(self, info, error):
		"""界面线程：刷新内置状态行并播报；不写外部服务的结果文本。"""
		try:
			self.refreshButton.Enable(True)
			if info is None:
				message = error or _("Unknown error")
				self._applyBuiltinState(
					"broken",
					BUILTIN_STATUS_FAILED % message,
					BUILTIN_HINT_LOG,
				)
				ui.message(message)
				return
			self._builtinInfo = info
			state, status, hint = _builtinState(info)
			self._applyBuiltinState(state, status, hint)
			ui.message(status)
		except RuntimeError:
			# 用户在探测期间关闭了设置对话框：忽略迟到的结果即可
			pass

	def setTestResult(self, text: str, ok):
		"""把结果同时写到面板与语音输出，方便屏幕阅读器用户。"""
		self.testResultText.SetLabel(text)
		self.testResultText.Wrap(640)
		self.testResultText.GetParent().Layout()
		ui.message(text)

	def onRegexKeyHook(self, event):
		"""处理多行文本框的回车键，确保其换行而不是关闭对话框"""
		keycode = event.GetKeyCode()
		if keycode in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			# 手动插入换行符
			self.regexFiltersEdit.WriteText("\n")
			# 不执行 event.Skip()，从而拦截该事件，不让对话框捕获到回车
			return
		# 其他按键正常放行
		event.Skip()

	# ---------------------------------------------------------------- 保存

	def onSave(self):
		conf = config.conf[CONFIG_SECTION]
		conf["backend"] = normalizeBackend(self.selectedBackend())
		conf["builtinAdvanced"] = dumpAdvanced(self._builtinAdvanced)
		base = normalizeServiceBase(self.serviceUrlEdit.GetValue())
		# 基址写回规范化结果；非法地址保留用户原样输入，便于发现笔误
		conf["serviceUrl"] = base or self.serviceUrlEdit.GetValue().strip()
		# 组合框显示值可能是模型 id，实际保存"请求端点"，配置语义始终稳定
		conf["model"] = self.modelTarget(self.currentModel()) or DEFAULT_MODEL
		conf["serviceToken"] = self.serviceTokenEdit.GetValue().strip()
		conf["requestTimeout"] = float(self.requestTimeoutEdit.GetValue() / 1000)
		conf["imageFormat"] = int(self.imageFormatList.GetSelection())
		conf["visualize"] = bool(self.visualizeCheckBox.GetValue())
		conf["scoreThresh"] = float(self.scoreThreshEdit.GetValue() / 100)
		conf["detLimitSideLen"] = int(self.detLimitEdit.GetValue())
		conf["notifyOnError"] = bool(self.notifyOnErrorCheckBox.GetValue())
		conf["regions"] = regionModel.toJson(self.getRegions())
		conf["mergeCapture"] = bool(self.mergeCaptureCheckBox.GetValue())
		conf["queueSpeech"] = bool(self.queueSpeechCheckBox.GetValue())
		conf["interval"] = float(self.intervalEdit.GetValue() / 1000)
		conf["threshold"] = float(self.similarityThresholdEdit.GetValue() / 100)
		conf["regexFilters"] = self.regexFiltersEdit.GetValue()
