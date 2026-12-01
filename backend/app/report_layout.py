"""Report layout from Ann-L1/official-document-template, source blob 0c2cad917ed72e5f187d90c698928c96d399d040.

MIT License

Copyright (c) 2026

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
from docx.shared import Cm


def set_page_setup(document, doc_type="official"):
    """
    设置页面：A4纸，上3.7cm，下3.5cm，左2.7cm，右2.5cm。
    公文页脚距底部2.8cm（一字线距版心下边缘7mm）；
    报告页脚距底部2.0cm。
    """
    section = document.sections[0]

    # A4 纸张尺寸
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)

    # 页边距
    section.top_margin = Cm(3.7)
    section.bottom_margin = Cm(3.5)
    section.left_margin = Cm(2.7)
    section.right_margin = Cm(2.5)

    # 页脚距离底部
    if doc_type == "official":
        # 一字线距版心下边缘7mm：3.5cm - 0.7cm = 2.8cm
        section.footer_distance = Cm(2.8)
    else:
        section.footer_distance = Cm(2.0)
