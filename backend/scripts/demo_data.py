"""Gate 6 examples. Each question has two independently scorable parts."""

from dataclasses import dataclass
from typing import Literal


def _students(group: int) -> tuple[str, ...]:
    return (f"student{group}", *(f"c0{group}_{i:02}" for i in range(2, 11)))


FIRST, SECOND = _students(1), _students(2)
EXTRA_ACCOUNTS = tuple(
    (username, name, "student", code)
    for code, roster, names in (
        ("C01", FIRST, "陈晨 林清 周宁 王悦 刘澄 苏晴 罗文 许安 杨帆"),
        ("C02", SECOND, "吴桐 李晓 方远 叶青 王洋 朱明 孙欣 黄乐 郑航"),
    )
    for username, name in zip(roster[1:], names.split(), strict=True)
)

MAIN = "Python 程序设计"
CONTROL = "数据处理基础"
TOPICS = ("循环", "函数", "数组", "字符串", "文件操作")
GRADED_STUDENTS = FIRST[:8] + SECOND[:8]


@dataclass(frozen=True)
class Task:
    code: str
    name: str
    kind: Literal["homework", "test"]
    start_day: int
    end_day: int
    graded: bool
    students: tuple[str, ...]
    questions: tuple[tuple[str, str, str], ...]
    first_class_only: bool = False

    @property
    def title(self) -> str:
        return f"{'作业' if self.kind == 'homework' else '测试'} {self.code[1:]} · {self.name}"


MAIN_TASKS = (
    Task(
        code="H1",
        name="基础练习",
        kind="homework",
        start_day=-28,
        end_day=-22,
        graded=True,
        students=GRADED_STUDENTS,
        questions=(
            ("写出 list(range(1, 5)) 的结果和其中各数之和。", "[1, 2, 3, 4]", "10"),
            (
                "写出求平方的函数定义和调用它计算 3 的平方的表达式。",
                "def square(x): return x*x",
                "square(3)",
            ),
            ("a = [3, 5, 8]，求 a[0] 和 a[-1]。", "3", "8"),
            ("s = 'Hi'，求 s.lower() 和 len(s)。", "hi", "2"),
            ("分别写出只读文本和追加文本时 open 的模式。", "r", "a"),
        ),
    ),
    Task(
        code="T1",
        name="阶段测验",
        kind="test",
        start_day=-14,
        end_day=-13,
        graded=True,
        students=GRADED_STUDENTS,
        questions=(
            ("写出 list(range(2, 9, 3)) 的结果和循环次数。", "[2, 5, 8]", "3"),
            ("定义 f(x) = 2*x+1 的 Python 函数，并求 f(4)。", "def f(x): return 2*x+1", "9"),
            ("a = [9, 2, 5]，求 a[1:] 和 sorted(a)。", "[2, 5]", "[2, 5, 9]"),
            ("s = 'a,b,a'，求 s.split(',') 和 s.count('a')。", "['a', 'b', 'a']", "2"),
            ("文件对象为 f，分别写出读取一行和关闭文件的调用。", "f.readline()", "f.close()"),
        ),
    ),
    Task(
        code="H2",
        name="记录整理",
        kind="homework",
        start_day=-6,
        end_day=-3,
        graded=False,
        students=FIRST[:2] + SECOND[:2],
        questions=(
            ("遍历 range(6)，列出其中的奇数及其总和。", "[1, 3, 5]", "9"),
            (
                "定义返回两数中较大值的函数，并求它对 2、5 的返回值。",
                "def larger(a, b): return max(a, b)",
                "5",
            ),
            ("a = [4, 2, 4]，求 a.count(4) 和 a.index(2)。", "2", "1"),
            ("s = ' abc '，求 s.strip() 和原字符串长度。", "abc", "5"),
            (
                "写出以 UTF-8 覆盖写入 a.txt 的打开语句和写入 Hi 的语句。",
                "f = open('a.txt', 'w', encoding='utf-8')",
                "f.write('Hi')",
            ),
        ),
    ),
    Task(
        code="H3",
        name="序列与文本",
        kind="homework",
        start_day=-2,
        end_day=90,
        graded=False,
        students=("c01_02", "c02_02"),
        questions=(
            ("列出 range(5, 0, -2) 的各项和项数。", "5, 3, 1", "3"),
            (
                "写出将摄氏温度转为华氏温度的函数，并求 0°C 对应值。",
                "def fahrenheit(c): return c*1.8+32",
                "32",
            ),
            ("a = [1, 2, 3]，求 a[::-1] 和 a[:2]。", "[3, 2, 1]", "[1, 2]"),
            ("s = 'Cat'，求 s.upper() 和 s.replace('C', 'B')。", "CAT", "Bat"),
            (
                "写出用 with 只读打开 a.txt 的语句头和读取全文的语句。",
                "with open('a.txt', 'r') as f:",
                "text = f.read()",
            ),
        ),
    ),
    Task(
        code="T2",
        name="一班随堂测验",
        kind="test",
        start_day=-1,
        end_day=90,
        graded=False,
        students=("c01_02",),
        questions=(
            ("从 1 到 10（含）中有几个偶数？它们的和是多少？", "5", "30"),
            (
                "写出判断整数为偶数的函数，并求传入 7 的结果。",
                "def even(n): return n%2 == 0",
                "False",
            ),
            ("a = [4, 8, 1]，执行 a.pop() 的返回值和剩余列表是什么？", "1", "[4, 8]"),
            ("s = 'Python'，求 s[:2] 和 s.find('th')。", "Py", "2"),
            ("分别写出二进制只读和二进制覆盖写入的模式。", "rb", "wb"),
        ),
        first_class_only=True,
    ),
)

CONTROL_TASKS = (
    Task(
        code="D1",
        name="数据清洗",
        kind="homework",
        start_day=-12,
        end_day=-9,
        graded=True,
        students=("student1",),
        questions=(
            ("遍历 [4, -1, 0, 8]，求正数的个数和总和。", "2", "12"),
            ("写出取绝对值的内置函数名和传入 -6 的结果。", "abs", "6"),
            ("a = [7, 4, 9]，求 min(a) 和 max(a)。", "4", "9"),
            ("s = 'A|B'，求 s.split('|') 和 s.replace('|', ',')。", "['A', 'B']", "A,B"),
            (
                "写出读取 CSV 的标准库模块名，以及用它读取文件对象 f 的表达式。",
                "csv",
                "csv.reader(f)",
            ),
        ),
    ),
)
