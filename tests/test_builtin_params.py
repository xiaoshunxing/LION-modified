# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 xiaoshunxing
"""`lion.builtinParams` 的离线测试。

覆盖：4 组 19 项高级参数的元数据完整性、``-1``/空串缺省语义、JSON 清洗
（未知键/基础项/越界/类型错误全部丢弃）、规范化序列化与摘要。
"""

from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nvda_stubs  # noqa: E402

nvda_stubs.install()
nvda_stubs.package("lion")

from lion import builtinParams  # noqa: E402

BASIC_KEYS = ("textScore", "detLimitSideLen")


class SchemaTests(unittest.TestCase):
	def testFourGroupsAndNineteenParams(self):
		self.assertEqual(len(builtinParams.PARAM_GROUPS), 4)
		self.assertEqual(len(builtinParams.PARAM_KEYS), 19)
		self.assertEqual(len(builtinParams.PARAM_SPECS), 19)

	def testKeysUniqueAndBasicExcluded(self):
		keys = [entry[0] for _title, items in builtinParams.PARAM_GROUPS for entry in items]
		self.assertEqual(len(keys), len(set(keys)), "参数键不能重复")
		for basic in BASIC_KEYS:
			self.assertNotIn(basic, keys, "基础项不应出现在高级参数里")

	def testEveryParamHasOfficialNameAndTooltip(self):
		for key in builtinParams.PARAM_KEYS:
			with self.subTest(key=key):
				self.assertIn(key, builtinParams.OFFICIAL_NAMES)
				self.assertTrue(builtinParams.OFFICIAL_NAMES[key])
				self.assertEqual(builtinParams.officialName(key), builtinParams.OFFICIAL_NAMES[key])

	def testKindsAndOptionsAreWellFormed(self):
		for _title, items in builtinParams.PARAM_GROUPS:
			for key, label, kind, options, tooltip in items:
				with self.subTest(key=key):
					self.assertTrue(label)
					self.assertTrue(tooltip)
					self.assertIn(kind, ("int", "float", "tristate", "enum"))
					if kind in ("int", "float"):
						self.assertEqual(len(options), 2)
						self.assertLess(options[0], options[1])
					elif kind == "tristate":
						self.assertEqual(options, ())
					else:
						self.assertTrue(options)
						self.assertNotIn("", options)

	def testGroupTitlesAreStable(self):
		titles = [title for title, _items in builtinParams.PARAM_GROUPS]
		self.assertEqual(len(titles), len(set(titles)))
		self.assertEqual(len(titles), 4)


class LoadTests(unittest.TestCase):
	def testEmptyInputsReturnEmptyDict(self):
		for raw in ("", "{}", None, [], 42, "not json", '{"a": 1}'):
			with self.subTest(raw=raw):
				self.assertEqual(builtinParams.loadAdvanced(raw), {})

	def testValidValuesAreKept(self):
		raw = json.dumps(
			{
				"maxSideLen": 2000,
				"widthHeightRatio": 8,
				"preprocess": "false",
				"detLimitType": "max",
				"detScoreMode": "fast",
				"intraOpNumThreads": 4,
			}
		)
		self.assertEqual(
			builtinParams.loadAdvanced(raw),
			{
				"maxSideLen": 2000,
				"widthHeightRatio": 8.0,
				"preprocess": False,
				"detLimitType": "max",
				"detScoreMode": "fast",
				"intraOpNumThreads": 4,
			},
		)

	def testSentinelsAreDropped(self):
		raw = json.dumps(
			{
				"maxSideLen": -1,
				"detThresh": -1.0,
				"preprocess": "",
				"detLimitType": "",
				"clsThresh": None,
			}
		)
		self.assertEqual(builtinParams.loadAdvanced(raw), {})

	def testBasicKeysUnknownKeysAndBadTypesAreDropped(self):
		raw = json.dumps(
			{
				"textScore": 0.9,
				"detLimitSideLen": 1200,
				"bogus": 1,
				"maxSideLen": True,
				"minSideLen": "abc",
				"clsThresh": {"x": 1},
			}
		)
		self.assertEqual(builtinParams.loadAdvanced(raw), {})

	def testOutOfRangeValuesAreDropped(self):
		raw = json.dumps(
			{
				"maxSideLen": 999999,
				"clsBatchNum": 1000,
				"detThresh": 5.0,
				"detLimitType": "middle",
			}
		)
		self.assertEqual(builtinParams.loadAdvanced(raw), {})

	def testTristateAcceptsBoolAndCommonStrings(self):
		self.assertEqual(builtinParams.loadAdvanced({"preprocess": True}), {"preprocess": True})
		self.assertEqual(builtinParams.loadAdvanced({"preprocess": "on"}), {"preprocess": True})
		self.assertEqual(builtinParams.loadAdvanced({"preprocess": "false"}), {"preprocess": False})
		self.assertEqual(builtinParams.loadAdvanced({"preprocess": "off"}), {"preprocess": False})

	def testNumericStringsAreCoerced(self):
		self.assertEqual(
			builtinParams.loadAdvanced({"maxSideLen": "2000", "detThresh": "0.3"}),
			{"maxSideLen": 2000, "detThresh": 0.3},
		)

	def testDictInputIsAccepted(self):
		self.assertEqual(builtinParams.loadAdvanced({"clsThresh": 0.9}), {"clsThresh": 0.9})


class DumpTests(unittest.TestCase):
	def testDumpIsNormalizedAndSorted(self):
		dumped = builtinParams.dumpAdvanced({"preprocess": True, "clsThresh": 0.9, "maxSideLen": -1})
		self.assertEqual(json.loads(dumped), {"clsThresh": 0.9, "preprocess": True})
		self.assertLess(dumped.index("clsThresh"), dumped.index("preprocess"))

	def testDumpDropsBasicKeys(self):
		dumped = builtinParams.dumpAdvanced({"textScore": 0.5, "detLimitSideLen": 800})
		self.assertEqual(json.loads(dumped), {})

	def testRoundTrip(self):
		values = {"maxSideLen": 1600, "useDilation": False, "detScoreMode": "slow"}
		self.assertEqual(builtinParams.loadAdvanced(builtinParams.dumpAdvanced(values)), values)


class SummaryTests(unittest.TestCase):
	def testEmptySaysAllFollow(self):
		self.assertEqual(builtinParams.summary("{}"), "All follow RapidOCR")

	def testCountsOnlyValidEntries(self):
		self.assertEqual(builtinParams.summary({"maxSideLen": 2000}), "1 customised")
		self.assertEqual(
			builtinParams.summary({"maxSideLen": 2000, "textScore": 0.5, "bogus": 1}),
			"1 customised",
		)


if __name__ == "__main__":
	unittest.main(verbosity=2)
