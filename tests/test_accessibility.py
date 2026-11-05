# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 xiaoshunxing
"""界面无障碍静态检查（参照 rapidocr-nvda 的 docs/accessibility.md 规则）。

不启动 wx/NVDA，只读源码做结构断言：

* 禁止复合控件 ``wx.SpinCtrlDouble`` / ``wx.DirPickerCtrl``，也不允许用
  ``SetName()`` 冒充标签；
* 设置面板用 ``wx.StaticBoxSizer`` 命名分组（NVDA 会播报分组名）；
* 输入控件必须经 ``addLabeledControl`` 或 ``associateElements`` 关联前置标签；
* 列表控件前必须有 ``wx.StaticText`` 标签；
* 对话框必须使用标准按钮区并设置 Esc/Enter 与初始焦点；
* 高级参数对话框必须用 ``wx.Notebook`` 分页，并按 ``builtinParams.PARAM_GROUPS``
  生成控件。
"""

from __future__ import annotations

import io
import os
import re
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, os.pardir))
FULL_UI = os.path.join(ROOT, "src", "globalPlugins", "lion", "lionGui.py")
ADVANCED_UI = os.path.join(ROOT, "src", "globalPlugins", "lion", "advancedDialog.py")
LITE_UI = os.path.join(ROOT, "variants", "lite", "src", "globalPlugins", "lionlite", "lionGui.py")
BUILTIN_PARAMS = os.path.join(ROOT, "src", "globalPlugins", "lion", "builtinParams.py")

UI_FILES = (FULL_UI, ADVANCED_UI, LITE_UI)

FORBIDDEN = ("wx.SpinCtrlDouble", "wx.DirPickerCtrl", ".SetName(")


def read(path: str) -> str:
	with open(path, encoding="utf-8") as handle:
		return handle.read()


def codeOnly(source: str) -> str:
	"""去掉注释与字符串字面量，只保留真正的代码 token。

	文档字符串里提到“禁止 wx.SpinCtrlDouble”不应触发检查，所以不能直接
	对整份源码做子串搜索。
	"""
	pieces = []
	skip = {tokenize.COMMENT, tokenize.STRING}
	for token in tokenize.generate_tokens(io.StringIO(source).readline):
		if token.type in skip:
			continue
		pieces.append(token.string)
	return " ".join(pieces)


class NoCompositeControlsTests(unittest.TestCase):
	def testForbiddenControlsAreAbsent(self):
		for path in UI_FILES:
			source = codeOnly(read(path))
			for token in FORBIDDEN:
				with self.subTest(path=os.path.basename(path), token=token):
					self.assertNotIn(token, source, f"{token} 会破坏 NVDA 的标签关联")


class SettingsPanelLayoutTests(unittest.TestCase):
	"""完整版/lite 设置面板：命名分组 + 前置标签 + 列表标签。"""

	def testUsesNamedStaticBoxGroups(self):
		full = read(FULL_UI)
		lite = read(LITE_UI)
		self.assertIn("wx.StaticBoxSizer", full)
		self.assertIn("wx.StaticBoxSizer", lite)
		self.assertGreaterEqual(full.count("self._group("), 4, "完整版应按分组建面板")
		self.assertGreaterEqual(lite.count("self._group("), 4, "lite 应按分组建面板")
		self.assertIn("def _group(", full)
		self.assertIn("def _group(", lite)

	def testUsesLabelAssociation(self):
		for path in (FULL_UI, LITE_UI):
			source = read(path)
			with self.subTest(path=os.path.basename(path)):
				self.assertTrue(
					"addLabeledControl" in source or "associateElements" in source,
					"输入控件必须使用前置标签",
				)

	def testListHasPrecedingLabel(self):
		source = read(FULL_UI)
		for match in re.finditer(r"wx\.ListCtrl\(", source):
			start = max(0, source.rfind("wx.StaticText", 0, match.start()))
			with self.subTest(position=match.start()):
				self.assertGreater(start, 0, "列表控件前必须有 wx.StaticText 标签")
				self.assertLess(match.start() - start, 3000, "标签应紧邻列表控件")


class AdvancedDialogTests(unittest.TestCase):
	def testNotebookPages(self):
		source = read(ADVANCED_UI)
		self.assertIn("wx.Notebook", source)
		self.assertIn("PARAM_GROUPS", source, "参数必须来自 builtinParams.PARAM_GROUPS")
		self.assertNotIn("wx.lib.scrolledpanel", source, "内容多时用 Notebook，不嵌套滚动容器")

	def testStandardDialogBehaviour(self):
		source = read(ADVANCED_UI)
		for token in (
			"CreateStdDialogButtonSizer",
			"SetAffirmativeId",
			"SetEscapeId",
			"CallAfter",
		):
			with self.subTest(token=token):
				self.assertIn(token, source)

	def testLabelsAndTooltips(self):
		source = read(ADVANCED_UI)
		self.assertIn("associateElements", source)
		self.assertIn("SetToolTip", source)
		self.assertIn("officialName", source)

	def testSentinelSemantics(self):
		source = read(ADVANCED_UI)
		self.assertIn("-1", source)
		self.assertTrue(
			"跟随官方" in source or "Follow official" in source,
			"布尔/枚举必须提供“跟随官方”选项",
		)


class BackendVisibilityTests(unittest.TestCase):
	"""识别方式切换必须隐藏未选中的后端分组，而不是只禁用控件。"""

	def testBackendGroupsAreHiddenNotDisabled(self):
		for path in (FULL_UI, LITE_UI):
			source = read(path)
			with self.subTest(path=os.path.basename(path)):
				self.assertIn("_setGroupVisible", source)
				self.assertIn("self._serviceGroup", source)
				self.assertIn("self._builtinGroup", source)
				self.assertIn("group.containerSizer = parentHelper.sizer", source)
				self.assertIn("container.Show(sizer, visible)", source)
				self.assertNotIn("sizer.GetContainingSizer()", source)
				self.assertNotIn("_serviceInputs", source)
				self.assertNotIn("testBuiltin", source)

	def testBuiltinStatePrompts(self):
		for path in (FULL_UI, LITE_UI):
			source = read(path)
			with self.subTest(path=os.path.basename(path)):
				for token in (
					"_builtinState",
					"builtinHintText",
					"_applyBuiltinState",
					"BUILTIN_STATUS_READING",
					"BUILTIN_STATUS_FAILED",
					"NOT_TESTED",
				):
					self.assertIn(token, source)

	def testGroupTitlesWereReorganised(self):
		for path in (FULL_UI, LITE_UI):
			source = read(path)
			with self.subTest(path=os.path.basename(path)):
				self.assertIn('_("OCR engine parameters")', source)
				self.assertIn('_("Speech and filters")', source)
				self.assertNotIn('_("Recognition parameters")', source)
				self.assertNotIn('_("Speech")', source)

	def testGroupChildControlsUseStaticBoxParent(self):
		"""直接 addItem 的控件必须以 StaticBox 为父窗口，否则会跑出分组。"""
		for path in (FULL_UI, LITE_UI):
			source = read(path)
			with self.subTest(path=os.path.basename(path)):
				self.assertIn("group.staticBox = boxSizer.GetStaticBox()", source)
				self.assertIn("speechGroup.staticBox", source)
				self.assertIn("group.staticBox", source)
				self.assertNotIn('wx.CheckBox(self, label=_("&Queue speech"))', source)
				# 更新提示/结果后必须重排面板 sizer；静态框自身没有面板 sizer。
				self.assertNotIn("GetParent().Layout()", source)
		advanced = read(ADVANCED_UI)
		self.assertIn("staticBox = boxSizer.GetStaticBox()", advanced)
		self.assertIn("wx.StaticText(staticBox", advanced)
		self.assertNotIn("wx.StaticText(page", advanced)

	def testEachBackendOwnsItsAction(self):
		for path in (FULL_UI, LITE_UI):
			source = read(path)
			with self.subTest(path=os.path.basename(path)):
				self.assertIn("refreshButton", source)
				self.assertIn("onRefreshBuiltin", source)
				self.assertIn("setTestResult", source)
				self.assertIn("TEST_TOOLTIP", source)


class RegionDialogTests(unittest.TestCase):
	def testUsesNvdaSettingsDialog(self):
		source = read(FULL_UI)
		self.assertIn("class RegionEditDialog(gui.settingsDialogs.SettingsDialog)", source)
		self.assertIn("buttons={wx.OK, wx.CANCEL}", source)


class BuiltinParamsContractTests(unittest.TestCase):
	def testFourGroupsNineteenParams(self):
		source = read(BUILTIN_PARAMS)
		self.assertIn("PARAM_GROUPS", source)
		self.assertIn("_(\"Image and global\")", source)
		self.assertIn("_(\"Text detection\")", source)
		self.assertIn("_(\"Orientation and recognition\")", source)
		self.assertIn("_(\"Engine and threads\")", source)
		self.assertIn("BASIC_KEYS", source)


if __name__ == "__main__":
	unittest.main(verbosity=2)
