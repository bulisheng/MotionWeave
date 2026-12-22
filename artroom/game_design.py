"""Local reference cards shared by art direction, prompting and playtests."""
from copy import deepcopy

CARDS=[
 dict(id="focus",title="第一眼先看谁",role=["director","scene","review"],source="威廉·詹姆斯《心理学原理》卷一，第十一章 Attention（1890）",
      url="https://psychclassics.yorku.ca/James/Principles/prin11.htm",read="章节原文",
      reason="注意意味着选择。抢眼的装饰也可能让人错过真正要做的事。",
      tryIt="关掉路线提示，把画面给没看过的人短看一次。问他第一眼看到什么，再让他指出目标。",
      brief="只保留一个主要视觉落点。先压低与行动无关的装饰，再看主角和目标能否被迅速找到。"),
 dict(id="mass",title="只看剪影和明暗",role=["character","director","review"],source="哈罗德·斯皮德《素描的实践与科学》V、IX、XIV（1913）",
      url="https://www.gutenberg.org/ebooks/14264",read="原书相关章节",
      reason="先比较轮廓、负形和明暗大块，再看细节。颜色丰富并不保证主角会从背景中分离。",
      tryIt="切到灰阶检查明暗，再看剪影。手里的关键道具若和身体连成一团，先改手臂角度或留空隙。",
      brief="用清晰的大块明暗表现体积，道具与躯干之间留辨认空隙。去掉细线后仍能读出职业和姿势。"),
 dict(id="group",title="让道路连起来",role=["scene","director","review"],source="马克斯·韦特海默《知觉形式的组织法则》（1923，英译本）",
      url="https://psychclassics.yorku.ca/Wertheimer/Forms/forms.htm",read="论文译文",
      reason="靠近、相似以及共同运动会影响分组。用同样节奏重复的装饰可能构成假路。",
      tryIt="先隐藏辅助线，在岔口检查路面与路标能否连成走向。平移镜头，看依附于地面的物件是否滑动。",
      brief="用连续地面和同类路标引导到出口。把无关景物成组放到路外，在转向处留白，避免装饰形成另一条假路。"),
 dict(id="pose",title="动作发生前能猜到吗",role=["animator","character","review"],source="Frank Thomas 与 Ollie Johnston 官网《Principles of Physical Animation》#2、#3、#5、#9",
      url="https://www.frankanollie.com/PhysicalAnimation.html",read="作者网站的动画原则说明",
      reason="预备动作提示方向。清晰的姿势、主次动作和时间安排能帮助观者判断意图。",
      tryIt="在动作峰值前暂停，先猜下一步。再逐帧看受力点、道具接触和收势。新动作要保留原绑定。",
      brief="先给可读的预备姿势，主动作的方向与峰值清楚，次要部件稍后收势。负重脚或握持点按意图保持接触。"),
 dict(id="state",title="下一步和结果都要明确",role=["director","review"],source="唐纳德·诺曼《设计心理学 1：日常的设计》修订版，第 1、2、4、5 章",
      url="https://jnd.org/books/the-design-of-everyday-things-revised-and-expanded-edition/",read="作者的修订说明与章节提纲",also="https://jnd.org/affordance-conventions-and-design-part-2/",
      reason="可发现性、约束和反馈能帮助人判断操作是否生效。先让阻挡原因可见，再要求用户返回修改。",
      tryIt="检查角色、地图和动作名称，核对起终点。断路时先改地图。确认导出的工程能重新打开，再交给团队。",
      brief="起点、终点和不可通过的边缘要有能辨认的形状。发生阻挡时要能看出原因。"),
 dict(id="color",title="颜色之外还剩什么",role=["scene","character","review"],source="W3C · WCAG 2.2 Understanding 1.4.1 Use of Color",
      url="https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html",read="标准解释，借用于游戏提示",
      reason="仅靠颜色区分状态会让部分人错过信号。颜色可以与轮廓、文字、位置配合。",
      tryIt="打开路线，检查起点圆环和终点旗帜。隐藏颜色后再找一次目标。灰阶不能代替色觉或真机测试。",
      brief="道路、障碍与出口同时用轮廓和位置区分，不要只用红绿差别。")
]

def cards():
    return deepcopy(CARDS)

def advice(role,scope):
    if scope=="repair":return "只修指定部件，保留接触点与识别轮廓。"
    return " ".join(c['brief'] for c in CARDS if role in c['role'])

def prepare_catalog(catalog):
    # Restrict navigation, never mutate archived projects or the full-tool API.
    catalog=deepcopy(catalog)
    keep={"director","character","animator","scene","review"}
    catalog['jobs']={key:catalog['jobs'][key] for key in ('director','character','animator','scene','review')}
    catalog['actions']={k:v for k,v in catalog['actions'].items() if k in keep}
    catalog['presets']={k:v for k,v in catalog['presets'].items() if v['product']=='game'}
    catalog['products']={"game":"游戏"}
    return catalog
