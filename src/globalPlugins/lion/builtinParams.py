# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 xiaoshunxing
"""内置 RapidOCR 的高级参数：分组、缺省语义与 JSON 读写。

本模块只描述 **rapidocr-nvda 已公开的调用方参数**（``CALLER_ALLOWED_KEYS`` 中
除两个基础项之外的部分），不依赖 wx，便于单元测试与 lite 复用。

缺省语义与 RapidOCR 插件保持一致：

* 数值 ``-1`` = 不写入该参数，由 RapidOCR 使用官方默认；
* 布尔/枚举空串 ``""`` = 跟随官方；
* LION 的配置里只保存“非缺省”的值，因此默认 ``{}`` 表示全部跟随。

调用方传入的参数仍可能被 RapidOCR 自己的“高级参数”锁定项忽略，这是其公开
行为，LION 的界面与手册会说明。
"""

from __future__ import annotations

import json

import addonHandler

addonHandler.initTranslation()

#: 作为基础项常驻设置面板、不在高级对话框里重复出现的两个参数。
BASIC_KEYS = frozenset(("textScore", "detLimitSideLen"))

#: 参数名 -> RapidOCR 官方参数键（显示在标签括号里，便于对照官方文档）。
OFFICIAL_NAMES = {
	"maxSideLen": "Global.max_side_len",
	"minSideLen": "Global.min_side_len",
	"minHeight": "Global.min_height",
	"widthHeightRatio": "Global.width_height_ratio",
	"preprocess": "Global.use_preprocess_img",
	"verticalPadding": "Global.use_vertical_padding",
	"returnWordBox": "Global.return_word_box",
	"detThresh": "Det.thresh",
	"detBoxThresh": "Det.box_thresh",
	"detUnclipRatio": "Det.unclip_ratio",
	"detMaxCandidates": "Det.max_candidates",
	"detLimitType": "Det.limit_type",
	"detScoreMode": "Det.score_mode",
	"useDilation": "Det.use_dilation",
	"clsThresh": "Cls.cls_thresh",
	"clsBatchNum": "Cls.cls_batch_num",
	"recBatchNum": "Rec.rec_batch_num",
	"intraOpNumThreads": "EngineConfig.onnxruntime.intra_op_num_threads",
	"interOpNumThreads": "EngineConfig.onnxruntime.inter_op_num_threads",
}

#: 参数分组：``(组名, ((key, 标签, kind, options, tooltip), ...))``。
#:
#: kind：
#:  * ``"int"`` -> options 为 ``(min, max)``
#:  * ``"float"`` -> options 为 ``(min, max)``
#:  * ``"tristate"`` -> options 为空
#:  * ``"enum"`` -> options 为可选值元组（不含空串）
PARAM_GROUPS = (
	(
		_("Image and global"),
		(
			(
				"maxSideLen",
				_("Max image side (px)"),
				"int",
				(-1, 10000),
				_("Global.max_side_len; official default 2000. Larger images are scaled down."),
			),
			(
				"minSideLen",
				_("Min image side (px)"),
				"int",
				(-1, 10000),
				_("Global.min_side_len; official default 30. Smaller images are scaled up."),
			),
			(
				"minHeight",
				_("Min padded height (px)"),
				"int",
				(-1, 10000),
				_("Global.min_height; official default 30. Used when padding single-line crops."),
			),
			(
				"widthHeightRatio",
				_("Padding aspect ratio"),
				"float",
				(-1.0, 50.0),
				_("Global.width_height_ratio; official default 8. Wider text is padded vertically."),
			),
			(
				"preprocess",
				_("Preprocess image"),
				"tristate",
				(),
				_("Global.use_preprocess_img; official default on. Turn off to ignore the side-length limits."),
			),
			(
				"verticalPadding",
				_("Vertical padding"),
				"tristate",
				(),
				_("Global.use_vertical_padding; official default on. Turn off to ignore padding settings."),
			),
			(
				"returnWordBox",
				_("Return word boxes"),
				"tristate",
				(),
				_("Global.return_word_box; official default off. Needed for word-level navigation in the NVDA result window."),
			),
		),
	),
	(
		_("Text detection"),
		(
			(
				"detThresh",
				_("Binarisation threshold"),
				"float",
				(-1.0, 1.0),
				_("Det.thresh; official default 0.3."),
			),
			(
				"detBoxThresh",
				_("Box threshold"),
				"float",
				(-1.0, 1.0),
				_("Det.box_thresh; official default 0.5."),
			),
			(
				"detUnclipRatio",
				_("Box unclip ratio"),
				"float",
				(-1.0, 5.0),
				_("Det.unclip_ratio; official default 1.6."),
			),
			(
				"detMaxCandidates",
				_("Max candidates"),
				"int",
				(-1, 100000),
				_("Det.max_candidates; official default 1000."),
			),
			(
				"detLimitType",
				_("Side limit type"),
				"enum",
				("min", "max"),
				_("Det.limit_type; official default min."),
			),
			(
				"detScoreMode",
				_("Score mode"),
				"enum",
				("fast", "slow"),
				_("Det.score_mode; official default fast."),
			),
			(
				"useDilation",
				_("Dilation"),
				"tristate",
				(),
				_("Det.use_dilation; official default on."),
			),
		),
	),
	(
		_("Orientation and recognition"),
		(
			(
				"clsThresh",
				_("Orientation threshold"),
				"float",
				(-1.0, 1.0),
				_("Cls.cls_thresh; official default 0.9."),
			),
			(
				"clsBatchNum",
				_("Orientation batch size"),
				"int",
				(-1, 128),
				_("Cls.cls_batch_num; official default 6."),
			),
			(
				"recBatchNum",
				_("Recognition batch size"),
				"int",
				(-1, 128),
				_("Rec.rec_batch_num; official default 6."),
			),
		),
	),
	(
		_("Engine and threads"),
		(
			(
				"intraOpNumThreads",
				_("Inference threads"),
				"int",
				(-1, 64),
				_("EngineConfig.onnxruntime.intra_op_num_threads; official default -1 (auto)."),
			),
			(
				"interOpNumThreads",
				_("Operator threads"),
				"int",
				(-1, 64),
				_("EngineConfig.onnxruntime.inter_op_num_threads; official default -1 (auto)."),
			),
		),
	),
)

#: 扁平化的 ``key -> (kind, options)``，供加载/校验使用。
PARAM_SPECS = {
	key: (kind, options)
	for _title, items in PARAM_GROUPS
	for key, _label, kind, options, _tooltip in items
}

#: 所有高级参数的键（顺序与界面一致）。
PARAM_KEYS = tuple(PARAM_SPECS)

_UNSET = object()


def _coerceInt(options, value):
	if isinstance(value, bool) or value is None:
		return _UNSET
	try:
		number = int(value)
	except (TypeError, ValueError):
		return _UNSET
	minimum, maximum = options
	if number == -1:
		return _UNSET
	if number < minimum or number > maximum:
		return _UNSET
	return number


def _coerceFloat(options, value):
	if isinstance(value, bool) or value is None:
		return _UNSET
	try:
		number = float(value)
	except (TypeError, ValueError):
		return _UNSET
	if number == -1.0:
		return _UNSET
	minimum, maximum = options
	if number < minimum or number > maximum:
		return _UNSET
	return round(number, 4)


def _coerceTristate(value):
	if isinstance(value, bool):
		return value
	if value is None:
		return _UNSET
	text = str(value).strip().lower()
	if text == "":
		return _UNSET
	if text in ("true", "1", "on", "yes"):
		return True
	if text in ("false", "0", "off", "no"):
		return False
	return _UNSET


def _coerceEnum(options, value):
	if not isinstance(value, str):
		return _UNSET
	text = value.strip()
	if not text or text not in options:
		return _UNSET
	return text


def _coerce(kind, options, value):
	if kind == "int":
		return _coerceInt(options, value)
	if kind == "float":
		return _coerceFloat(options, value)
	if kind == "tristate":
		return _coerceTristate(value)
	if kind == "enum":
		return _coerceEnum(options, value)
	return _UNSET


def loadAdvanced(raw) -> dict:
	"""把配置里的 JSON 清洗成 ``{key: value}``（只含非缺省项）。

	接受 JSON 字符串或已解析的 dict；未知键、基础项、``-1``/``""`` 缺省值、
	越界值与类型错误都会被丢弃。任何异常输入都返回 ``{}``，不会抛异常。
	"""
	if isinstance(raw, dict):
		stored = raw
	elif isinstance(raw, str):
		try:
			stored = json.loads(raw or "{}")
		except (TypeError, ValueError):
			return {}
	else:
		return {}
	if not isinstance(stored, dict):
		return {}
	result = {}
	for key, value in stored.items():
		if key in BASIC_KEYS:
			continue
		spec = PARAM_SPECS.get(key)
		if spec is None:
			continue
		kind, options = spec
		normalized = _coerce(kind, options, value)
		if normalized is _UNSET:
			continue
		result[key] = normalized
	return result


def dumpAdvanced(values) -> str:
	"""规范化后序列化成配置字符串；缺省项不会写入。"""
	return json.dumps(loadAdvanced(values), ensure_ascii=False, sort_keys=True)


def summary(values) -> str:
	"""设置面板上的摘要：全部跟随 / 已自定义 N 项。"""
	count = len(loadAdvanced(values))
	if count <= 0:
		return _("All follow RapidOCR")
	return _("%(count)d customised") % {"count": count}


def officialName(key: str) -> str:
	"""参数名 -> 官方参数键；未知键原样返回。"""
	return OFFICIAL_NAMES.get(key, key)
