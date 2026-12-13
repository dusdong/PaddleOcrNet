"""解析固定 SLANet 词表中的行与 td，保留原标签步。"""
import re


def parse(tokens):
    rows, sections = [], []
    current = None
    i = 0
    while i < len(tokens):
        tag = tokens[i]
        if current is None:
            if tag == '<tr>':
                current = []
                rows.append(current)
            elif tag in ('<thead>', '<tbody>') and not sections:
                sections.append(tag)
            elif sections and tag == '</'+sections[-1][1:]:
                sections.pop()
            else:
                raise ValueError('行外标签或分段不配对')
        elif tag == '</tr>':
            current = None
        elif tag in ('<td></td>', '<td', '<td>'):
            start = i
            attributes = {}
            if tag == '<td':
                while i+1 < len(tokens):
                    match = re.fullmatch(r' (row|col)span="([1-9][0-9]*)"', tokens[i+1])
                    if not match:
                        break
                    axis, number = match.groups()
                    if axis in attributes:
                        raise ValueError('重复跨度')
                    i += 1
                    attributes[axis] = (i, int(number))
                i += 1
                if not attributes or tokens[i:i+1] != ['>']:
                    raise ValueError('跨度起始标签缺失')
            if tag != '<td></td>':
                i += 1
                if tokens[i:i+1] != ['</td>']:
                    raise ValueError('缺少 td 闭合')
            current.append((start, attributes))
        else:
            raise ValueError('不支持的行内标签')
        i += 1
    if current is not None or sections or not rows:
        raise ValueError('未闭合或无行')
    return rows


def place(row, col, height, width, occupied, count):
    """按 td 顺序跳过前行占位，不许越过一个已占槽来拼接跨度。"""
    while col in occupied:
        col += 1
    if row+height > count or col+width > 1024 or any(c in occupied for c in range(col,col+width)):
        raise ValueError('跨度越界或相交')
    return [row, col, height, width], occupied | {c:row+height for c in range(col,col+width)}


def grid(tokens):
    cells, widths, occupied = [], [], {}
    try:
        rows = parse(tokens)
        for r, row in enumerate(rows):
            occupied = {c:end for c,end in occupied.items() if end>r}
            col = 0
            for _, attrs in row:
                h,w = [attrs.get(k,(None,1))[1] for k in ('row','col')]
                cell,occupied = place(r,col,h,w,occupied,len(rows))
                cells.append(cell)
                col = cell[1]+w
            if not occupied or len(occupied)!=max(occupied)+1:
                raise ValueError('空行或未覆盖槽')
            widths.append(len(occupied))
        if len(set(widths)) != 1:
            raise ValueError('行宽不齐')
        return dict(valid=True,cells=cells,widths=widths)
    except ValueError as exc:
        return dict(valid=False,cells=[],reason=str(exc),widths=widths,prefix=cells)
