"""消融探针：用可执行检查代替智能体评分。

为什么不用智能体（诚实说明）：
本机没有可用的独立 agent 运行器（CodeBuddy CLI 未安装），
所以无法做"3 次独立复现 + 独立评判模型"的盲法实验。
**编造智能体评分是造假**，比不做更糟。

替代方案：把"文档有没有用"变成一个可执行问题——
  如果删掉某份文档后，所有自动化检查仍然全绿、任务仍然可完成，
  那这份文档对"让智能体做对"就没有可测贡献。

这不是完美替代（文档可能影响非机械化的判断质量），
但它给出的是**真实数据**，不是编的。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_tests(workdir):
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=os.path.join(workdir, "l2-processing"),
                       capture_output=True, text=True, timeout=600)
    out = r.stdout + r.stderr
    for line in out.split("\n"):
        if line.startswith("Ran ") or line.startswith("OK") or line.startswith("FAILED"):
            print("   ", line)
    return r.returncode == 0


def main():
    print("=" * 70)
    print("探针 1：删掉文档后，代码和检查还成立吗")
    print("=" * 70)
    for cond in ("A", "B", "C"):
        d = os.path.join(ROOT, ".ablation", cond)
        mds = []
        for dp, dn, fn in os.walk(d):
            if ".git" in dp:
                continue
            mds += [f for f in fn if f.endswith(".md")]
        total = sum(os.path.getsize(os.path.join(dp, f))
                    for dp, dn, fn in os.walk(d) if ".git" not in dp
                    for f in fn if f.endswith(".md"))
        print("\n[%s] %d 份文档 / %.0f KB" % (cond, len(mds), total / 1024))
        ok = run_tests(d)
        print("    结果:", "全绿" if ok else "有失败")


if __name__ == "__main__":
    main()
