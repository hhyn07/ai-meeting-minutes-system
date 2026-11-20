"""基線（v0.3 既有功能）在擴充點上的登記。由 main.create_app() 一定會呼叫，不放在 plugins/：
外掛匯入失敗會被略過，但基線功能不能因此消失。登記是冪等的，可重複呼叫。
"""
from . import hooks
from .exporters import markdown
from .services import postprocess, prompt


def register() -> None:
    hooks.register_template("general", "通用", "一般會議（預設）", None)
    hooks.register_summarize_strategy("single", postprocess.summarize_single)
    hooks.add_postprocessor(postprocess.validate_sources, 100)
    hooks.add_prompt_rule(prompt.template_rule)
    hooks.register_exporter(markdown.EXT, markdown.MEDIA_TYPE, markdown.build)
