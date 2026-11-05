# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 xiaoshunxing
"""内置 RapidOCR 的高级参数对话框。

结构与无障碍做法对齐 rapidocr-nvda 的 ``advanced_dialog.py``：

* 每个输入控件前先创建 ``wx.StaticText`` 标签，再用 ``associateElements`` 关联，
  读屏会把前面的静态文本当作控件名；
* 整数用 ``wx.SpinCtrl``、小数用右对齐的 ``wx.TextCtrl``、开关/枚举用
  ``wx.Choice``；不使用内部 HWND 会破坏标签关联的复合控件；
* 19 个参数按 ``builtinParams.PARAM_GROUPS`` 分成 4 个 ``wx.Notebook`` 页签，
  每页再套一个命名 ``wx.StaticBoxSizer`` 分组（NVDA 会播报分组名）；
* 底部使用标准按钮区，``SetAffirmativeId`` / ``SetEscapeId`` 保证 Enter/Esc
  行为，打开后把焦点放到第一个参数。

缺省语义：数值 ``-1`` 与开关/枚举的“跟随官方”都不写入参数，由 RapidOCR 使用
官方默认；只有非缺省项才放进 ``self.values``，供设置面板用 ``dumpAdvanced``
写回配置。本模块不 import ocrClient，可被 lite 变体直接复用。
"""

from __future__ import annotations

import addonHandler
import wx
from gui import guiHelper
from logHandler import log
import ui

addonHandler.initTranslation()

from .builtinParams import PARAM_GROUPS, loadAdvanced, officialName  # noqa: E402

#: 三态选项的显示文本与写回值（空串 = 跟随官方）。
_TRISTATE_LABELS = [_("Follow official"), _("On"), _("Off")]
_TRISTATE_VALUES = ("", "true", "false")

#: 顶部说明：缺省语义、覆盖范围与基础项位置。
_HINT = _(
	"Values of -1 or “Follow official” are not written to the parameters, so RapidOCR "
	"uses its official defaults. A specific value overrides this call only; if RapidOCR "
	"has locked the same parameter itself, RapidOCR wins. Adjust the minimum recognition "
	"score, detection longest side and request timeout in the settings panel."
)


def _speak(text: str) -> None:
	"""播报一条提示；没有 ui 时退化为调试日志。"""
	try:
		ui.message(text)
	except Exception:  # noqa: BLE001 - 播报失败不能影响对话框
		log.debug(str(text))


class BuiltinAdvancedDialog(wx.Dialog):
	"""内置 RapidOCR 的高级调用参数对话框。"""

	def __init__(self, parent, values=None):
		super().__init__(
			parent,
			title=_("Built-in RapidOCR advanced settings"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		#: 只含非缺省项；设置面板读取它并用 ``dumpAdvanced`` 写回配置。
		self.values = loadAdvanced(values)
		#: key -> (kind, control, options)，保存与恢复默认时遍历。
		self._controls = {}
		self._firstControl = None
		self._build()
		self.SetMinSize((680, 470))
		self.SetSize((720, 500))
		self.CentreOnParent()
		wx.CallAfter(self._focusFirst)

	# ------------------------------------------------------------- 界面构建

	def _build(self) -> None:
		outer = wx.BoxSizer(wx.VERTICAL)

		hint = wx.StaticText(self, label=_HINT)
		hint.Wrap(680)
		outer.Add(hint, flag=wx.EXPAND | wx.ALL, border=10)

		notebook = wx.Notebook(self)
		for title, items in PARAM_GROUPS:
			notebook.AddPage(self._buildPage(notebook, title, items), title)
		outer.Add(notebook, proportion=1, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=10)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		resetButton = wx.Button(self, label=_("Restore all official defaults"))
		resetButton.Bind(wx.EVT_BUTTON, self._onReset)
		buttons.Add(resetButton, flag=wx.ALIGN_CENTER_VERTICAL)
		buttons.AddStretchSpacer()
		buttons.Add(
			self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL),
			flag=wx.ALIGN_CENTER_VERTICAL,
		)
		outer.Add(buttons, flag=wx.EXPAND | wx.ALL, border=10)

		self.SetSizer(outer)
		self.SetAffirmativeId(wx.ID_OK)
		self.SetEscapeId(wx.ID_CANCEL)
		self.Bind(wx.EVT_BUTTON, self._onSave, id=wx.ID_OK)

	def _buildPage(self, parent, title: str, items) -> wx.Panel:
		"""一个页签：命名 StaticBox 分组 + 逐项“标签（官方参数名）+ 控件”。"""
		page = wx.Panel(parent)
		boxSizer = wx.StaticBoxSizer(wx.VERTICAL, page, label=title)
		helper = guiHelper.BoxSizerHelper(page, sizer=boxSizer)
		staticBox = boxSizer.GetStaticBox()

		for key, label, kind, options, tooltip in items:
			# 标签文本带官方参数名，便于用户对照 RapidOCR 文档。
			labelText = f"{label}（{officialName(key)}）"
			# 必须先创建 StaticText 再创建控件：读屏取前面紧邻的标签作为控件名。
			labelControl = wx.StaticText(staticBox, label=labelText)
			control = self._makeControl(staticBox, kind, options, self.values.get(key))
			control.SetToolTip(tooltip)
			helper.addItem(
				guiHelper.associateElements(labelControl, control),
				flag=wx.EXPAND | wx.BOTTOM,
				border=8,
			)
			self._controls[key] = (kind, control, options)
			if self._firstControl is None:
				self._firstControl = control

		page.SetSizer(boxSizer)
		return page

	# --------------------------------------------------------------- 控件

	@staticmethod
	def _makeControl(parent, kind: str, options, value):
		"""按参数类型创建原生控件，并用已保存的值初始化。"""
		if kind == "int":
			minimum, maximum = options
			control = wx.SpinCtrl(parent, min=minimum, max=maximum)
			control.SetValue(int(value) if _isNumber(value) else -1)
			return control
		if kind == "float":
			# 浮点参数用右对齐 TextCtrl：复合微调控件的内部窗口会丢标签关联。
			control = wx.TextCtrl(parent, style=wx.TE_RIGHT)
			if _isNumber(value) and float(value) != -1.0:
				control.SetValue(f"{float(value):g}")
			else:
				control.SetValue("-1")
			return control
		if kind == "tristate":
			control = wx.Choice(parent, choices=_TRISTATE_LABELS)
			if value is None or value == "":
				control.SetSelection(0)
			elif isinstance(value, str):
				enabled = value.strip().lower() in ("true", "1", "on", "yes")
				control.SetSelection(1 if enabled else 2)
			else:
				control.SetSelection(1 if value else 2)
			return control
		# enum：第一项固定为“跟随官方”，其后直接显示官方取值（min/max、fast/slow）。
		control = wx.Choice(parent, choices=[_("Follow official")] + [option for option in options])
		if value in options:
			control.SetSelection(list(options).index(value) + 1)
		else:
			control.SetSelection(0)
		return control

	@staticmethod
	def _readControl(kind: str, control, options):
		"""读取一个控件的值；非法输入抛 ``ValueError``（由保存流程提示）。"""
		if kind == "int":
			return control.GetValue()
		if kind == "float":
			text = control.GetValue().strip()
			if not text:
				return -1.0
			try:
				number = float(text)
			except ValueError as error:
				raise ValueError(_("Please enter a number (-1 means follow the official default).")) from error
			if number == -1.0:
				return -1.0
			minimum, maximum = options
			if not (minimum <= number <= maximum):
				raise ValueError(
					_("Value out of range: %(minimum)s to %(maximum)s.")
					% {"minimum": minimum, "maximum": maximum}
				)
			return round(number, 4)
		if kind == "tristate":
			index = control.GetSelection()
			return _TRISTATE_VALUES[index if 0 <= index < len(_TRISTATE_VALUES) else 0]
		index = control.GetSelection()
		if index <= 0:
			return ""
		return options[index - 1] if index - 1 < len(options) else ""

	# --------------------------------------------------------------- 事件

	def _focusFirst(self) -> None:
		"""打开后把焦点放到第一个参数（与视觉/Tab 顺序一致）。"""
		if self._firstControl is not None:
			self._firstControl.SetFocus()

	def _onReset(self, event) -> None:
		"""全部恢复“跟随官方”（仍要按“确定”才写进面板）。"""
		for kind, control, _options in self._controls.values():
			if kind == "int":
				control.SetValue(-1)
			elif kind == "float":
				control.SetValue("-1")
			else:
				control.SetSelection(0)
		_speak(_("Restored all official defaults (applied after you confirm)."))

	def _onSave(self, event) -> None:
		"""校验并保存：只收非缺省项，非法输入不关闭对话框。"""
		values = {}
		for key, (kind, control, options) in self._controls.items():
			try:
				values[key] = self._readControl(kind, control, options)
			except ValueError as error:
				_speak(str(error))
				wx.MessageBox(str(error), _("Input error"), style=wx.ICON_ERROR, parent=self)
				control.SetFocus()
				return
		# loadAdvanced 再次过滤 -1/跟随官方，并做类型与范围归一化。
		self.values = loadAdvanced(values)
		_speak(_("Applied (takes effect after you confirm the settings panel)."))
		self.EndModal(wx.ID_OK)


def _isNumber(value) -> bool:
	"""``bool`` 在 Python 里是 int 子类，这里必须排除，避免 True 被当成 1。"""
	return isinstance(value, (int, float)) and not isinstance(value, bool)
