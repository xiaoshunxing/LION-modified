# SPDX-License-Identifier: GPL-2.0-or-later
# LION 修改版 lite（LION modified lite）settings panel for NVDA
# 本文件基于 LION 的 lionGui.py（作者 hwf1324 等）修改，
# 以单区域、原版式界面为基线，额外加入外部 PaddleOCR 服务、内置 RapidOCR、
# 模型/端点与高级参数设置。遵循 GNU GPL v2 或更高版本发布（见 COPYING.txt）。
#
# Copyright (C) 2025-2026 LION contributors
# Copyright (C) 2026 xiaoshunxing — 外部服务接入、内置 RapidOCR 与简洁版

import threading

import addonHandler
import config
import gui
import ui
from gui import guiHelper
from gui import nvdaControls
import wx

addonHandler.initTranslation()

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
CONFIG_SECTION = "LION-modified-lite"

#: "测试/获取模型"用的超时上限：避免在设置对话框里长时间阻塞 NVDA 主线程
TEST_CONNECTION_TIMEOUT = 2.5

#: 识别较慢的端点：跳过"发小图识别"这一步，避免误报超时
SLOW_ENDPOINT_SUFFIX = "/layout-parsing"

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


class LIONSettingsPanel(gui.settingsDialogs.SettingsPanel):
	title = _("LION modified lite")
	panelDescription = _("OCR method, backend settings and OCR area")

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

		self.modelCombo = group.addLabeledControl(
			_("&Model / endpoint:"),
			wx.ComboBox,
			style=wx.CB_DROPDOWN,
			choices=list(DEFAULT_MODEL_CHOICES),
		)
		self.modelCombo.SetValue(conf["model"] or DEFAULT_MODEL)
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
			_("Minimum &score (%):"),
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

		# ------------------------------------------------ 5. 识别区域（单区域）
		areaGroup = self._group(settingsSizerHelper, _("OCR area"))
		self.targetList = areaGroup.addLabeledControl(
			_("&OCR target:"),
			wx.Choice,
			choices=[
				_("Navigator object"),
				_("Whole Screen"),
				_("current window"),
				_("current control"),
			],
		)
		self.targetList.SetSelection(conf["target"])

		self.cropUpEdit = areaGroup.addLabeledControl(
			_("Crop &above (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=100,
			initial=conf["cropUp"],
		)
		self.cropDownEdit = areaGroup.addLabeledControl(
			_("Crop &below (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=100,
			initial=conf["cropDown"],
		)
		self.cropLeftEdit = areaGroup.addLabeledControl(
			_("Crop &left (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=100,
			initial=conf["cropLeft"],
		)
		self.cropRightEdit = areaGroup.addLabeledControl(
			_("Crop &right (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=0,
			max=100,
			initial=conf["cropRight"],
		)

		# ------------------------------------------------ 6. 朗读与过滤
		speechGroup = self._group(settingsSizerHelper, _("Speech and filters"))

		valInterval = config.conf.getConfigValidation((CONFIG_SECTION, "interval"))
		intervalMin = int(float(valInterval.kwargs["min"]) * 1000)
		intervalMax = int(float(valInterval.kwargs["max"]) * 1000)
		self.intervalEdit = speechGroup.addLabeledControl(
			_("OCR &interval (ms):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=intervalMin,
			max=intervalMax,
			initial=int(conf["interval"] * 1000),
		)

		valThreshold = config.conf.getConfigValidation((CONFIG_SECTION, "threshold"))
		thresholdMin = int(float(valThreshold.kwargs["min"]) * 100)
		thresholdMax = int(float(valThreshold.kwargs["max"]) * 100)
		self.similarityThresholdEdit = speechGroup.addLabeledControl(
			_("&Text similarity threshold (%):"),
			nvdaControls.SelectOnFocusSpinCtrl,
			min=thresholdMin,
			max=thresholdMax,
			initial=int(conf["threshold"] * 100),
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

		self._updateBackendUi()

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
		from .advancedDialog import BuiltinAdvancedDialog

		dialog = BuiltinAdvancedDialog(self, self._builtinAdvanced)
		try:
			if dialog.ShowModal() == wx.ID_OK:
				self._builtinAdvanced = dialog.values
				self.builtinSummary.SetLabel(summary(self._builtinAdvanced))
				self.builtinSummary.GetParent().Layout()
		finally:
			dialog.Destroy()

	# ------------------------------------------- 测试连接 / 获取模型列表

	def currentServiceBase(self) -> str:
		"""读取界面上的服务基址并规范化（未保存时也能用于测试）。"""
		return normalizeServiceBase(self.serviceUrlEdit.GetValue())

	def currentModel(self) -> str:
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
		self.modelCombo.SetValue(current or choices[0])

	def buildPanelClient(self, timeout: float) -> HttpOcrClient:
		return HttpOcrClient(
			self.serviceUrlEdit.GetValue().strip(),
			model=self.modelTarget(self.currentModel()),
			token=self.serviceTokenEdit.GetValue().strip(),
			timeout=timeout,
		)

	def onTestAndDiscover(self, event):
		"""外部服务：探活 → 获取模型列表 → 校验令牌 → 快端点识别测试（VL 跳过）。

		网络探测在后台线程执行，结果用 ``wx.CallAfter`` 回到界面线程；该按钮
		只属于外部服务分组。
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
					parts.append(detail)
					wx.CallAfter(self._applyProbeResult, [], parts, False)
					return
				parts.append(_("Connected; model list unavailable: %s") % (error or detail))
			tokenOk, tokenDetail = client.verifyToken(timeout=TEST_CONNECTION_TIMEOUT)
			parts.append(tokenDetail)
			if not tokenOk:
				wx.CallAfter(self._applyProbeResult, models, parts, False)
				return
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
		conf["serviceUrl"] = base or self.serviceUrlEdit.GetValue().strip()
		conf["model"] = self.modelTarget(self.currentModel()) or DEFAULT_MODEL
		conf["serviceToken"] = self.serviceTokenEdit.GetValue().strip()
		conf["requestTimeout"] = float(self.requestTimeoutEdit.GetValue() / 1000)
		conf["imageFormat"] = int(self.imageFormatList.GetSelection())
		conf["visualize"] = bool(self.visualizeCheckBox.GetValue())
		conf["scoreThresh"] = float(self.scoreThreshEdit.GetValue() / 100)
		conf["detLimitSideLen"] = int(self.detLimitEdit.GetValue())
		conf["notifyOnError"] = bool(self.notifyOnErrorCheckBox.GetValue())
		conf["interval"] = float(self.intervalEdit.GetValue() / 1000)
		conf["target"] = self.targetList.GetSelection()
		conf["threshold"] = float(self.similarityThresholdEdit.GetValue() / 100)
		conf["cropUp"] = self.cropUpEdit.GetValue()
		conf["cropLeft"] = self.cropLeftEdit.GetValue()
		conf["cropDown"] = self.cropDownEdit.GetValue()
		conf["cropRight"] = self.cropRightEdit.GetValue()
		conf["regexFilters"] = self.regexFiltersEdit.GetValue()
