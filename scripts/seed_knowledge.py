"""Seed the knowledge base with industrial defect inspection documents.

Generates professional knowledge documents in PDF, Word, PPT, HTML, and Markdown
formats covering 8 common industrial workpiece types. Documents are automatically
indexed into ChromaDB for RAG retrieval.

Usage:
    python scripts/seed_knowledge.py          # Generate + index all documents
    python scripts/seed_knowledge.py --clear   # Clear existing knowledge base first
"""

import asyncio
import io
import logging
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Workpiece Knowledge Content ──────────────────────────────────────────────

WORKPIECE_KNOWLEDGE = {
    "pcb": {
        "title": "PCB/PCBA印刷电路板组件",
        "category": "电子组件",
        "description": "PCB（Printed Circuit Board）及PCBA（Printed Circuit Board Assembly）是电子产品的核心载体，负责电气连接与信号传输。PCBA在PCB基础上完成元件贴装与焊接。",
        "applications": "消费电子、汽车电子、工业控制、医疗设备、通信设备",
        "defects": [
            {
                "type": "焊点桥接", "english": "Solder Bridging",
                "severity": "严重(Critical)",
                "description": "相邻焊盘或引脚之间的焊料意外连接，导致短路。桥接长度通常>0.1mm即可被AOI检测。常见于密间距QFP/BGA封装焊接。",
                "threshold": "任何可见桥接均判定为不合格（IPC-A-610 5.2.2）",
                "root_cause": "焊膏印刷量过大、回流焊温度曲线不当、元件贴装偏移、焊盘间距设计过小",
                "improvement": "优化钢网开孔设计、调整回流焊温度曲线、增加AOI检测频率",
            },
            {
                "type": "虚焊/冷焊", "english": "Cold Solder Joint",
                "severity": "主要(Major)",
                "description": "焊点表面呈现灰暗粗糙外观，焊料未完全熔融，引脚与焊盘之间存在微裂纹。电气连接不可靠，使用过程中可能发生间歇性故障。",
                "threshold": "焊点表面粗糙、无光泽、呈颗粒状外观即判定为不合格（IPC-A-610 5.2.3）",
                "root_cause": "回流焊温度不足、焊接时间过短、焊料合金质量问题、PCB或元件氧化",
                "improvement": "检查回流焊峰值温度、延长焊接时间、改善元件/PCB存储条件防止氧化",
            },
            {
                "type": "元件缺失", "english": "Missing Component",
                "severity": "严重(Critical)",
                "description": "BOM规定的元件未贴装到指定位置。AOI通过对比模板图像快速检测，属于100%必检项目。",
                "threshold": "任何缺失元件均判定为不合格（IPC-A-610 8.1）",
                "root_cause": "贴片机供料器故障、吸嘴堵塞、物料用完未报警、程序错误",
                "improvement": "建立供料器定期维护计划、增加物料消耗预警、贴装后AOI100%检查",
            },
            {
                "type": "立碑效应", "english": "Tombstoning",
                "severity": "主要(Major)",
                "description": "片式元件（如0402/0603电容电阻）一端翘起，形似墓碑。一端焊接正常，另一端完全脱离焊盘。",
                "threshold": "元件一端翘起角度>5°即判定为不合格",
                "root_cause": "两端焊盘热容量不均、焊膏印刷偏移、元件两端润湿力不平衡",
                "improvement": "优化焊盘设计使两端热容量匹配、调整贴装精度、优化回流焊升温速率",
            },
        ],
    },
    "metal_stamping": {
        "title": "金属冲压件",
        "category": "金属成型",
        "description": "金属冲压件通过模具对金属板料施加压力，使其产生塑性变形而获得所需形状和尺寸。广泛应用于汽车车身覆盖件、电子连接器端子、家电外壳等。",
        "applications": "汽车零部件（车身板、支架）、电子连接器、家电外壳、航空航天结构件",
        "defects": [
            {
                "type": "毛刺", "english": "Burr",
                "severity": "轻微(Minor)~主要(Major)",
                "description": "冲裁边缘残留的金属突起，由模具间隙过大或刃口磨损导致。毛刺高度是最关键的判定指标。",
                "threshold": "精密冲压件毛刺高度≤0.05mm；普通冲压件≤0.1mm；>0.3mm判定为不合格",
                "root_cause": "模具凸凹模间隙过大、刃口磨损钝化、材料硬度偏高、冲压速度不当",
                "improvement": "定期刃磨模具刃口、优化冲裁间隙（通常为料厚的5-10%）、选用合适硬度材料",
            },
            {
                "type": "裂纹", "english": "Crack / Fracture",
                "severity": "严重(Critical)",
                "description": "冲压件在弯曲或拉伸区域出现开裂，常见于高强钢冷冲压和深拉深工艺。裂纹沿晶界或穿晶扩展，会显著降低零件疲劳寿命。",
                "threshold": "任何可见裂纹均判定为不合格——裂纹不允许在任何位置存在",
                "root_cause": "材料延伸率不足、弯曲半径过小、模具圆角设计不当、材料纤维方向平行于弯曲线",
                "improvement": "增大弯曲半径（≥材料厚度）、选用高延伸率材料、优化排样使弯曲线与纤维方向垂直",
            },
            {
                "type": "回弹变形", "english": "Springback Deformation",
                "severity": "主要(Major)",
                "description": "冲压件脱模后因弹性恢复导致形状偏离设计尺寸，是高强钢和铝合金冲压中最常见的问题。角度回弹可达2-5°。",
                "threshold": "关键尺寸偏差超过公差±0.1mm判定为不合格",
                "root_cause": "材料弹性模量与屈服强度比值大、弯曲半径与料厚比大、未考虑回弹补偿",
                "improvement": "模具设计中增加回弹补偿角、采用精整工序、使用伺服冲床优化保压时间",
            },
            {
                "type": "拉深起皱", "english": "Wrinkling",
                "severity": "主要(Major)",
                "description": "冲压件法兰或侧壁区域出现波浪状褶皱，由压边力不足或材料流动不均匀引起。",
                "threshold": "皱褶高度>0.05mm（A级面）或>0.1mm（非外观面）判定为不合格",
                "root_cause": "压边力不足、拉深筋设计不当、坯料尺寸过大、润滑不均匀",
                "improvement": "增大压边力、优化拉深筋布局、减少坯料尺寸、均匀施加润滑",
            },
        ],
    },
    "injection_molding": {
        "title": "注塑件",
        "category": "塑料成型",
        "description": "注塑件是通过注塑机将熔融塑料注入模具型腔冷却成型获得的塑料制品。注塑工艺广泛应用于汽车内饰、电子外壳、医疗器械、日用品等。",
        "applications": "汽车内外饰件、3C电子外壳、医疗器械、包装容器、玩具",
        "defects": [
            {
                "type": "缩痕", "english": "Sink Mark",
                "severity": "轻微(Minor)~主要(Major)",
                "description": "注塑件表面出现的局部凹陷，通常发生在壁厚较大的区域（如加强筋根部、BOSS柱背面）。缩痕深度是外观件的关键判定指标。",
                "threshold": "A级外观面不允许任何可见缩痕；B级面缩痕深度≤0.05mm；功能性件深度≤0.1mm",
                "root_cause": "壁厚差过大（加强筋厚度>壁厚的60%）、保压压力/时间不足、冷却不均匀、熔体温度过高",
                "improvement": "加强筋厚度控制在壁厚的50-60%、增加保压压力和时间、优化冷却水道设计",
            },
            {
                "type": "飞边", "english": "Flash",
                "severity": "轻微(Minor)~主要(Major)",
                "description": "熔融塑料从模具分型面或顶针间隙溢出形成的薄片状多余材料。飞边影响装配精度和外观质量。",
                "threshold": "飞边厚度≤0.05mm且长度≤1mm可接受；超出需修整，无法修整则为不合格",
                "root_cause": "锁模力不足、模具分型面磨损或不平整、注射压力过高、材料粘度偏低",
                "improvement": "增大锁模力、修复模具分型面、降低注射压力、选用合适粘度的材料",
            },
            {
                "type": "翘曲变形", "english": "Warpage",
                "severity": "主要(Major)",
                "description": "注塑件脱模后发生整体或局部弯曲变形，偏离设计形状。翘曲量通常用平面度或轮廓度来衡量。",
                "threshold": "装配面平面度偏差≤0.2mm/100mm；非装配面≤0.5mm/100mm",
                "root_cause": "冷却不均匀（模具温差>10°C）、分子取向不一致、壁厚不均匀、脱模温度过高",
                "improvement": "优化冷却水道设计使温差<5°C、调整保压曲线控制收缩、模流分析优化浇口位置",
            },
            {
                "type": "银纹/气泡", "english": "Silver Streak / Bubble",
                "severity": "主要(Major)",
                "description": "注塑件表面或内部出现的银白色条纹或气孔，由材料中水分或挥发物在高温下气化造成。",
                "threshold": "A级面任何银纹均不合格；内部气泡>0.5mm²判定为不合格",
                "root_cause": "原料含水率过高（>0.1%）、料筒温度过高导致降解、注射速度过快包裹空气",
                "improvement": "严格按工艺要求烘干原料（通常80-100°C/2-4小时）、降低料筒温度、优化注射速度",
            },
        ],
    },
    "die_casting": {
        "title": "压铸件",
        "category": "金属成型",
        "description": "压铸件通过将熔融金属在高压下快速填充模具型腔并凝固成型。铝合金和锌合金压铸广泛应用于汽车动力总成、通信设备壳体和精密机械零件。",
        "applications": "汽车发动机缸体、变速箱壳体、通信基站散热器、电动工具壳体",
        "defects": [
            {
                "type": "气孔", "english": "Gas Porosity",
                "severity": "主要(Major)~严重(Critical)",
                "description": "铸件内部或表面出现的圆形光滑孔洞，由卷入气体或金属液凝固过程中气体析出形成。X-ray或CT检测可发现内部气孔。",
                "threshold": "关键受力区域单个气孔≤Φ0.5mm；非关键区域≤Φ1.0mm；气孔群总面积≤截面积的5%",
                "root_cause": "模具排气不足、浇注系统设计不当卷入气体、熔体含气量高、压射速度过快",
                "improvement": "优化模具排气槽设计、采用真空压铸、控制熔体除气处理、降低低速段压射速度",
            },
            {
                "type": "冷隔", "english": "Cold Shut",
                "severity": "严重(Critical)",
                "description": "两股金属液流汇合时因温度过低未能完全熔合形成的线状或沟槽状缺陷。冷隔严重降低铸件强度和密封性。",
                "threshold": "任何冷隔均判定为不合格——冷隔位置强度不足，不允许存在",
                "root_cause": "浇注温度偏低、充填速度过慢、模具温度过低、浇口位置不当导致流路过长",
                "improvement": "提高浇注温度（铝合金通常640-680°C）、提高压射速度、预热模具至180-220°C",
            },
            {
                "type": "缩松", "english": "Shrinkage Porosity",
                "severity": "主要(Major)",
                "description": "铸件厚大截面处因补缩不足形成的分散性微孔，呈海绵状。常见于壁厚突变区域。",
                "threshold": "受力区域缩松面积≤3mm²且不影响密封性；密封要求区域不允许任何缩松",
                "root_cause": "铸件壁厚设计不均、浇口凝固过早阻断补缩通道、增压压力不足",
                "improvement": "优化产品设计减少壁厚突变、增加冒口/溢流槽、提高增压压力和建压时间",
            },
            {
                "type": "浇不足/缺肉", "english": "Misrun",
                "severity": "严重(Critical)",
                "description": "金属液未能完全填充模具型腔导致铸件不完整，通常在薄壁或远端区域出现。",
                "threshold": "任何浇不足均判定为不合格",
                "root_cause": "浇注温度过低流动性不足、充填速度不够、模具排气不良、壁厚过薄(<0.8mm)",
                "improvement": "提高浇注温度和压射速度、改善模具排气、适当增大薄壁区域厚度",
            },
        ],
    },
    "cnc_machining": {
        "title": "CNC机加工件",
        "category": "机械加工",
        "description": "CNC（Computer Numerical Control）机加工件通过数控机床精确去除材料获得所需形状和精度。包括铣削、车削、钻孔、磨削等工艺，是精密制造的核心工艺。",
        "applications": "航空航天精密零件、医疗器械植入物、半导体设备零部件、精密模具",
        "defects": [
            {
                "type": "表面粗糙度超差", "english": "Surface Roughness Out of Spec",
                "severity": "主要(Major)",
                "description": "加工表面粗糙度Ra值超过图纸规定要求。粗糙度过大会影响配合精度、密封性和疲劳寿命。",
                "threshold": "图纸要求Ra≤0.8μm，实测>0.8μm即不合格；精密配合面通常要求Ra≤0.4μm",
                "root_cause": "刀具磨损或崩刃、切削参数不当（进给过大、转速不当）、机床主轴振动、冷却不足",
                "improvement": "定期检测刀具磨损（建立刀具寿命管理）、优化切削参数、检查主轴跳动量",
            },
            {
                "type": "尺寸超差", "english": "Dimensional Out of Tolerance",
                "severity": "严重(Critical)~主要(Major)",
                "description": "加工后实际尺寸超出图纸规定的公差范围。IT6-IT7为精密加工常见公差等级。",
                "threshold": "按照图纸公差执行：一般尺寸±0.05mm，精密尺寸±0.01mm，超精密±0.005mm",
                "root_cause": "刀具补偿设置错误、工件装夹变形、机床热变形、测量基准不统一",
                "improvement": "使用在机测量系统实时补偿、优化装夹方案减少变形、控制车间恒温(20±2°C)",
            },
            {
                "type": "振纹/刀纹", "english": "Chatter Mark",
                "severity": "轻微(Minor)~主要(Major)",
                "description": "加工表面呈现规则的波纹状痕迹，由切削过程中的自激振动（颤振）产生。振纹影响表面质量和尺寸精度。",
                "threshold": "密封面不允许振纹；外观面振纹深度≤Ra1.6μm可接受",
                "root_cause": "刀具悬伸过长（L/D>4）、切削参数处于不稳定区域、工件/夹具刚性不足",
                "improvement": "缩短刀具悬伸量（L/D<3）、使用减振刀杆、调整转速避开共振区、增强装夹刚性",
            },
            {
                "type": "毛刺/翻边", "english": "Burr / Rollover",
                "severity": "轻微(Minor)",
                "description": "加工边缘残留的微小金属突起，是切削加工不可避免的副产物。需要后续去毛刺工序处理。",
                "threshold": "配合面/密封面毛刺高度≤0.02mm；一般面≤0.05mm；外观面无可见毛刺",
                "root_cause": "刀具钝化、切削参数不当、材料韧性高（如铝合金）、加工路径未做倒角处理",
                "improvement": "及时更换锋利刀具、增加程序倒角/去毛刺路径、使用高压冷却液辅助断屑",
            },
        ],
    },
    "welding": {
        "title": "焊接组件",
        "category": "连接工艺",
        "description": "焊接组件通过熔化焊材或母材将两个或多个金属零件永久连接。包括电弧焊、激光焊、电阻焊、搅拌摩擦焊等工艺。焊接质量直接决定结构强度和安全性。",
        "applications": "汽车白车身、压力容器、钢结构建筑、船舶制造、管道工程",
        "defects": [
            {
                "type": "气孔", "english": "Porosity",
                "severity": "主要(Major)",
                "description": "焊缝内部或表面出现的圆形孔洞，单个或成群分布。气孔减少有效承载面积，严重时会形成贯穿性泄漏通道。",
                "threshold": "单个气孔≤Φ1mm且任意100mm焊缝内气孔总面积≤10mm²（ISO 5817 Level C）",
                "root_cause": "保护气体流量不足或被风吹散、母材表面有油污/锈蚀/水分、焊材受潮",
                "improvement": "增大保护气流量（MIG/MAG焊15-20L/min）、焊前严格清理坡口和母材表面、焊材按规定烘干存储",
            },
            {
                "type": "未熔合", "english": "Lack of Fusion",
                "severity": "严重(Critical)",
                "description": "焊缝金属与母材之间或焊道层间未形成冶金结合，存在微观间隙。超声检测(UT)或射线检测(RT)可发现。",
                "threshold": "任何未熔合缺陷均判定为不合格（ISO 5817），因为焊缝截面被削弱且形成应力集中",
                "root_cause": "焊接电流过小、焊接速度过快、焊丝位置偏离坡口、坡口表面清理不彻底",
                "improvement": "增大焊接电流/减小焊接速度、调整焊丝对中、彻底清理层间氧化皮",
            },
            {
                "type": "咬边", "english": "Undercut",
                "severity": "轻微(Minor)~主要(Major)",
                "description": "焊缝趾部（焊缝与母材交界处）出现的凹陷沟槽，减小了母材有效厚度，形成应力集中。",
                "threshold": "深度≤0.5mm（板厚≤10mm）或≤1.0mm（板厚>10mm）；连续长度≤25mm（ISO 5817 Level C）",
                "root_cause": "焊接电流过大导致母材过度熔化、焊接速度过快填充不足、焊枪角度不当",
                "improvement": "适当降低电流、调整焊枪角度（通常与水平面呈60-70°）、增加摆动停留时间",
            },
            {
                "type": "焊接变形", "english": "Welding Distortion",
                "severity": "主要(Major)",
                "description": "焊接热循环导致的构件尺寸和形状变化，包括角变形、弯曲变形、收缩变形和波浪变形。",
                "threshold": "关键装配尺寸偏差超出图纸公差即不合格；非关键尺寸按ISO 13920公差等级执行",
                "root_cause": "焊接热输入不均匀、焊缝布置不对称、拘束条件不当、焊后冷却过快",
                "improvement": "采用对称焊接顺序、预置反变形量、使用工装夹具约束、焊后热处理消除应力",
            },
        ],
    },
    "connector": {
        "title": "电子连接器",
        "category": "电子组件",
        "description": "电子连接器是实现电路间电气连接和信号传输的关键元件，广泛应用于各类电子设备和系统中。连接器可靠性直接影响整个电子系统的性能和寿命。",
        "applications": "汽车线束连接器、板对板连接器、高速数据传输接口、工业控制连接器",
        "defects": [
            {
                "type": "插针弯曲/损坏", "english": "Bent / Damaged Pin",
                "severity": "严重(Critical)",
                "description": "连接器插针发生弯曲、折断或偏位，导致无法正常对插或接触不良。通常在使用不当或运输过程中发生。",
                "threshold": "插针位置度偏差>0.15mm或弯曲角度>3°即判定不合格",
                "root_cause": "粗暴插拔操作、连接器未对准强行插入、包装/运输中碰撞、模具磨损导致注塑尺寸超差",
                "improvement": "增加导向结构设计、使用防误插键位、改进包装保护设计、加强来料位置度检查",
            },
            {
                "type": "镀层缺陷", "english": "Plating Defect",
                "severity": "主要(Major)",
                "description": "连接器接触区域镀金/镀锡层出现起皮、针孔、不均匀或露底现象，影响接触电阻和耐腐蚀性能。",
                "threshold": "接触区域镀层厚度不足（金镀层<0.4μm Au over Ni）、露底面积>0.1mm²为不合格",
                "root_cause": "电镀前清洗不彻底、镀液成分偏差、电流密度不均匀、基材表面粗糙度不良",
                "improvement": "加强电镀前超声波清洗、定期分析镀液成分并调整、优化挂具设计保证电流均匀分布",
            },
            {
                "type": "保持力不足", "english": "Low Retention Force",
                "severity": "主要(Major)",
                "description": "连接器端子与护套之间的保持力低于规范要求，使用中可能出现端子退PIN现象。",
                "threshold": "端子推出力<规范下限（通常0.5-2N per contact）判定为不合格",
                "root_cause": "护套注塑尺寸偏大（型腔磨损）、端子倒刺设计不良、材料回弹量计算不当",
                "improvement": "定期检查护套内腔尺寸、优化端子倒刺高度和角度设计、使用插入力/保持力测试仪100%检测",
            },
            {
                "type": "接触电阻异常", "english": "High Contact Resistance",
                "severity": "严重(Critical)",
                "description": "连接器对接后接触电阻超过规范值（通常要求≤10mΩ），导致信号衰减、发热甚至连接失效。",
                "threshold": "接触电阻>10mΩ（信号连接器）或>5mΩ（功率连接器）为不合格",
                "root_cause": "端子正压力不足、接触表面氧化/污染、母端弹片疲劳、公母端子材料不匹配",
                "improvement": "优化端子结构设计增加正压力、使用密封连接器防止氧化、来料100%接触电阻测试",
            },
        ],
    },
    "bearing": {
        "title": "轴承部件",
        "category": "精密机械",
        "description": "轴承是旋转机械的核心部件，通过滚动体（滚珠/滚柱）在内圈和外圈之间滚动来减小摩擦并支撑载荷。轴承精度和可靠性直接影响设备寿命和运行品质。",
        "applications": "汽车轮毂轴承、机床主轴轴承、风力发电机偏航轴承、航空航天发动机轴承",
        "defects": [
            {
                "type": "点蚀/麻点", "english": "Pitting",
                "severity": "严重(Critical)~主要(Major)",
                "description": "轴承滚道或滚动体表面出现的微小凹坑，由接触疲劳、电蚀或腐蚀造成。点蚀是轴承失效的最常见形式之一。",
                "threshold": "滚道面单个点蚀面积≤0.1mm²、深度≤0.01mm；分布密度≤3个/cm²（ABEC-5级要求）",
                "root_cause": "接触疲劳应力超过材料疲劳极限、润滑不足导致金属直接接触、电流通过轴承产生电蚀",
                "improvement": "选用高洁净度轴承钢（如100Cr6/GCr15）、确保充分润滑（油膜厚度>表面粗糙度）、电机接地防止轴电流",
            },
            {
                "type": "划伤/擦伤", "english": "Scoring / Scratching",
                "severity": "主要(Major)",
                "description": "轴承工作面出现线状划痕，通常由硬质颗粒进入润滑系统或安装过程中异物污染造成。",
                "threshold": "划伤深度≤0.005mm（精密轴承P4级）、宽度≤0.05mm可接受；超出需判定不合格",
                "root_cause": "润滑油脂含有硬质颗粒污染物、装配环境洁净度不达标、清洗工序残留金属屑",
                "improvement": "使用高过滤精度润滑系统（≤3μm）、装配在ISO Class 7洁净室进行、增加超声波清洗工序",
            },
            {
                "type": "磨损/剥落", "english": "Wear / Spalling",
                "severity": "严重(Critical)",
                "description": "轴承滚动接触表面材料成片脱落，形成不规则的凹坑或剥落区。这是接触疲劳的宏观表现，轴承寿命终结的标志。",
                "threshold": "任何剥落均为不合格——表示轴承已达到疲劳寿命终点，必须立即更换",
                "root_cause": "次表面夹杂物引发疲劳裂纹扩展、过载导致接触应力超限、安装不当导致局部应力集中",
                "improvement": "选用更高洁净度钢材（氧含量≤6ppm）、精确计算轴承寿命并设定更换周期、规范安装工具和工艺",
            },
            {
                "type": "锈蚀/腐蚀", "english": "Rust / Corrosion",
                "severity": "主要(Major)",
                "description": "轴承金属表面因水分或腐蚀介质侵入产生的氧化现象。锈蚀不仅破坏表面光洁度，还会加速疲劳失效。",
                "threshold": "精密轴承滚道面不允许任何锈蚀；非工作面轻微浮锈（可擦除）可接受",
                "root_cause": "密封失效导致水分/湿气进入、存储环境湿度>60%、防锈油涂覆不充分",
                "improvement": "改进密封结构设计（迷宫密封+唇式密封）、控制存储环境湿度<50%、使用长效防锈油",
            },
        ],
    },
}

# ── Document Generation Functions ────────────────────────────────────────────

def _cn_font_path():
    """Return path to a Chinese font file, preferring simhei.ttf for fpdf2 compatibility."""
    candidates = [
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simfang.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def generate_pdf(workpiece_key: str, data: dict) -> bytes:
    """Generate a PDF quality inspection standard document."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()

    font_path = _cn_font_path()
    font_name = "Helvetica"
    use_bold = False
    if font_path and os.path.exists(font_path):
        try:
            pdf.add_font("CN", "", font_path)
            pdf.add_font("CN", "B", font_path)
            font_name = "CN"
            use_bold = True
        except Exception:
            pass

    pdf.set_auto_page_break(True, 20)

    # Title
    pdf.set_font(font_name, "B" if use_bold else "", 16)
    pdf.cell(0, 12, f"{data['title']} - 质量检测标准", ln=True, align="C")
    pdf.ln(4)

    # Meta info
    pdf.set_font(font_name, "", 9)
    pdf.cell(0, 6, f"文档编号: DG-QS-{workpiece_key.upper()}-001", ln=True)
    pdf.cell(0, 6, f"适用范围: {data['applications']}", ln=True)
    pdf.cell(0, 6, "参考标准: IPC-A-610 / ISO 5817 / GB/T 2828.1", ln=True)
    pdf.ln(6)

    # Description
    pdf.set_font(font_name, "B" if use_bold else "", 12)
    pdf.cell(0, 8, "1. 工件概述", ln=True)
    pdf.set_font(font_name, "", 10)
    pdf.multi_cell(0, 5, data['description'])
    pdf.ln(4)

    # Defect catalog
    pdf.set_font(font_name, "B" if use_bold else "", 12)
    pdf.cell(0, 8, "2. 缺陷分类与判定标准", ln=True)
    pdf.ln(2)

    for i, d in enumerate(data['defects'], 1):
        # Defect header
        pdf.set_font(font_name, "B" if use_bold else "", 11)
        pdf.cell(0, 7, f"2.{i} {d['type']} ({d['english']})", ln=True)
        pdf.set_font(font_name, "", 10)

        # Severity
        pdf.cell(0, 6, f"严重等级: 【{d['severity']}】", ln=True)

        # Description
        pdf.cell(0, 6, "缺陷描述:", ln=True)
        pdf.multi_cell(0, 5, d['description'])
        pdf.ln(1)

        # Threshold
        pdf.set_font(font_name, "B" if use_bold else "", 10)
        pdf.cell(0, 6, "判定标准:", ln=True)
        pdf.set_font(font_name, "", 10)
        pdf.multi_cell(0, 5, d['threshold'])
        pdf.ln(1)

        # Root cause
        pdf.cell(0, 6, "根本原因:", ln=True)
        pdf.multi_cell(0, 5, d['root_cause'])
        pdf.ln(1)

        # Improvement
        pdf.cell(0, 6, "改善措施:", ln=True)
        pdf.multi_cell(0, 5, d['improvement'])

        pdf.ln(3)

    # Footer
    pdf.ln(6)
    pdf.set_font(font_name, "", 8)
    pdf.cell(0, 5, "--- 本文档由 DefectGuard AI 知识库系统自动生成 ---", ln=True, align="C")

    return bytes(pdf.output())


def generate_docx(workpiece_key: str, data: dict) -> bytes:
    """Generate a Word SOP document for inspection procedures."""
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()

    # Title
    title_para = doc.add_heading(f"{data['title']} - 检测作业指导书 (SOP)", level=0)
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Document control
    doc.add_paragraph(f"文档编号: DG-SOP-{workpiece_key.upper()}-001")
    doc.add_paragraph(f"适用范围: {data['applications']}")
    doc.add_paragraph(f"版本: A/0 | 生效日期: 2026-07-31")
    doc.add_paragraph("")

    # 1. Purpose and Scope
    doc.add_heading("1. 目的与范围", level=1)
    doc.add_paragraph(
        f"本作业指导书规定了{data['title']}的检测流程、判定标准和记录要求。"
        f"适用于来料检验(IQC)、过程检验(IPQC)和出货检验(OQC)环节。"
    )

    # 2. Reference Standards
    doc.add_heading("2. 参考标准", level=1)
    doc.add_paragraph("• IPC-A-610H: 电子组件的可接受性", style='List Bullet')
    doc.add_paragraph("• ISO 9001:2015: 质量管理体系要求", style='List Bullet')
    doc.add_paragraph("• GB/T 2828.1-2012: 计数抽样检验程序", style='List Bullet')
    doc.add_paragraph("• 客户特殊要求 (CSR)", style='List Bullet')

    # 3. Tools and Equipment
    doc.add_heading("3. 检测工具与设备", level=1)
    tools = [
        "AOI自动光学检测设备（分辨率≥10μm/pixel）",
        "工业显微镜（放大倍率10x-200x）",
        "三坐标测量仪 (CMM, 精度±0.003mm)",
        "表面粗糙度仪（精度±0.01μm）",
        "X-ray检测设备（CT扫描分辨率≥5μm）",
        "LED环形光源（色温5500K, 照度1000-1500 lux）",
        "数字游标卡尺（分辨率0.01mm）",
        "DefectGuard AI视觉检测系统（YOLOv8 + OpenCV）",
    ]
    for tool in tools:
        doc.add_paragraph(tool, style='List Bullet')

    # 4. Inspection Procedure
    doc.add_heading("4. 检测流程", level=1)

    steps = [
        ("4.1 准备工作", [
            "确认产品型号、批次号与检测任务单一致",
            "检查检测设备处于校准有效期内（校准标签/证书）",
            "清洁检测台面，确保无尘无污染",
            "佩戴防静电手环（ESD敏感产品）和洁净手套",
            "登录DefectGuard AI系统，选择对应的检测项目",
        ]),
        ("4.2 外观检查", [
            "在1000-1500 lux光照条件下进行目视检查",
            "检查产品整体外观一致性（颜色、光泽、纹理）",
            "确认产品标识/标签/序列号清晰可读",
            "记录明显的外观缺陷并拍照留档",
        ]),
        ("4.3 缺陷检测", [
            "将产品放置在检测台指定位置",
            "使用DefectGuard AI系统拍摄/扫描产品图像",
            "系统自动进行YOLOv8缺陷检测 + OpenCV图像分析",
            "复核AI检测结果：确认每个标记缺陷的真实性",
            "对AI低置信度(<70%)的检测结果进行人工判定",
            "使用显微镜或CMM对关键缺陷进行精确测量",
        ]),
        ("4.4 判定与处置", [
            f"按照{data['title']}质量标准对每个缺陷进行等级分类",
            "汇总检测结果：记录缺陷数量、类型、位置、严重度",
            "判定结论：合格(Pass) / 让步接收(Concession) / 不合格(Reject)",
            "不合格品隔离标识并按《不合格品管理程序》处理",
        ]),
        ("4.5 记录与报告", [
            "在DefectGuard AI系统中确认检测完成",
            "系统自动生成质检报告（含缺陷标注图和统计摘要）",
            "下载PDF报告并归档至质量管理系统",
            "检测数据和图像上传至数据中心备份",
        ]),
    ]

    for title, items in steps:
        doc.add_heading(title, level=2)
        for i, item in enumerate(items, 1):
            doc.add_paragraph(f"{i}. {item}")

    # 5. Acceptance Criteria
    doc.add_heading("5. 验收标准", level=1)
    doc.add_paragraph(f"以下为{data['title']}各缺陷类型的验收判定标准：")

    # Table
    table = doc.add_table(rows=1, cols=5)
    table.style = 'Light Grid Accent 1'
    header_cells = table.rows[0].cells
    headers = ['缺陷类型', '严重等级', '判定标准摘要', '检测方法', 'AQL']
    for i, h in enumerate(headers):
        header_cells[i].text = h

    for d in data['defects']:
        row_cells = table.add_row().cells
        row_cells[0].text = d['type']
        row_cells[1].text = d['severity']
        row_cells[2].text = d['threshold'][:80]
        # Map defect type to detection method
        if '尺寸' in d['type'] or '变形' in d['type'] or '翘曲' in d['type']:
            method = "CMM / 激光扫描"
        elif '表面' in d['type'] or '粗糙' in d['type']:
            method = "粗糙度仪 / 视觉"
        elif '气孔' in d['type'] or '缩松' in d['type']:
            method = "X-ray / CT"
        elif '电阻' in d['type']:
            method = "毫欧表 / 四线法"
        else:
            method = "AOI / 目视 / 显微镜"
        row_cells[3].text = method
        row_cells[4].text = "0.65" if "严重" in d['severity'] else "1.0"

    # 6. Safety and Quality Notes
    doc.add_heading("6. 注意事项", level=1)
    notes = [
        f"{data['title']}为{'精密' if workpiece_key in ('cnc_machining', 'bearing', 'connector') else '关键'}零部件，检测过程需严格按SOP执行",
        "发现严重(Critical)缺陷时立即启动《不合格品处理流程》并通知质量主管",
        "检测数据需保存至少3年，满足客户稽核和法规追溯要求",
        "定期参加缺陷判定一致性培训(GR&R)，确保检测人员间判定一致性>90%",
        "AI检测系统每周至少进行一次标准样件验证，确保检测精度稳定",
    ]
    for note in notes:
        doc.add_paragraph(note, style='List Bullet')

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_pptx(workpiece_key: str, data: dict) -> bytes:
    """Generate a PowerPoint defect case study presentation."""
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.enum.text import PP_ALIGN

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Slide 1: Title
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # Blank layout
    left = Inches(1)
    top = Inches(2)
    width = Inches(11)
    height = Inches(3.5)
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    p = tf.paragraphs[0]
    p.text = f"{data['title']}缺陷案例分析"
    p.font.size = Pt(40)
    p.font.bold = True
    p.alignment = PP_ALIGN.CENTER
    p2 = tf.add_paragraph()
    p2.text = "DefectGuard AI — 智能工业视觉检测知识库"
    p2.font.size = Pt(18)
    p2.alignment = PP_ALIGN.CENTER

    # Slide 2: Overview
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    txBox = slide.shapes.add_textbox(Inches(1), Inches(0.5), Inches(11), Inches(6))
    tf = txBox.text_frame
    p = tf.paragraphs[0]
    p.text = "工件概述与检测背景"
    p.font.size = Pt(32)
    p.font.bold = True
    items = [
        f"工件类型: {data['title']}",
        f"应用领域: {data['applications']}",
        f"概述: {data['description']}",
        f"主要检测挑战: 缺陷种类多、判定标准复杂、传统目检一致性差",
        f"AI检测方案: YOLOv8缺陷检测 + OpenCV图像分析 + ChromaDB知识库RAG检索",
    ]
    for item in items:
        p = tf.add_paragraph()
        p.text = item
        p.font.size = Pt(20)
        p.space_before = Pt(12)

    # Slides 3+: One slide per defect type
    for i, d in enumerate(data['defects']):
        slide = prs.slides.add_slide(prs.slide_layouts[6])

        # Title
        txBox = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(12), Inches(1))
        tf = txBox.text_frame
        p = tf.paragraphs[0]
        p.text = f"案例 {i+1}: {d['type']} ({d['english']})"
        p.font.size = Pt(30)
        p.font.bold = True

        # Content box
        txBox = slide.shapes.add_textbox(Inches(0.5), Inches(1.5), Inches(12), Inches(5.5))
        tf = txBox.text_frame
        tf.word_wrap = True

        sections = [
            ("严重等级", d['severity']),
            ("缺陷描述", d['description']),
            ("判定标准（阈值）", d['threshold']),
            ("根本原因分析", d['root_cause']),
            ("改善与预防措施", d['improvement']),
        ]

        for title, content in sections:
            p = tf.add_paragraph()
            p.text = f"▌{title}"
            p.font.size = Pt(20)
            p.font.bold = True
            p.space_before = Pt(8)

            p = tf.add_paragraph()
            p.text = content
            p.font.size = Pt(16)
            p.space_before = Pt(4)

    # Final slide
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    txBox = slide.shapes.add_textbox(Inches(1), Inches(3), Inches(11), Inches(1.5))
    tf = txBox.text_frame
    p = tf.paragraphs[0]
    p.text = "DefectGuard AI — 让每一次检测都精准可靠"
    p.font.size = Pt(36)
    p.font.bold = True
    p.alignment = PP_ALIGN.CENTER
    p2 = tf.add_paragraph()
    p2.text = "Powered by YOLOv8 + LangGraph + ChromaDB RAG"
    p2.font.size = Pt(16)
    p2.alignment = PP_ALIGN.CENTER

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def generate_html(workpiece_key: str, data: dict) -> bytes:
    """Generate an HTML knowledge reference page."""
    defect_rows = ""
    for d in data['defects']:
        defect_rows += f"""
        <tr>
            <td><strong>{d['type']}</strong><br/><small>{d['english']}</small></td>
            <td><span class="severity severity-{'critical' if '严重' in d['severity'] else 'major' if '主要' in d['severity'] else 'minor'}">{d['severity']}</span></td>
            <td>{d['description'][:200]}...</td>
            <td>{d['threshold']}</td>
        </tr>
        """

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{data['title']} - DefectGuard AI 质量检验知识库</title>
    <style>
        body {{ font-family: 'Microsoft YaHei', 'SimHei', sans-serif; margin: 0; padding: 20px; background: #f5f5f5; color: #333; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        h1 {{ color: #1a1a2e; border-bottom: 3px solid #1890ff; padding-bottom: 10px; }}
        h2 {{ color: #16213e; margin-top: 30px; border-left: 4px solid #1890ff; padding-left: 12px; }}
        .meta {{ color: #666; font-size: 14px; margin-bottom: 20px; }}
        .meta span {{ margin-right: 20px; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th {{ background: #1890ff; color: white; padding: 12px; text-align: left; }}
        td {{ padding: 10px 12px; border-bottom: 1px solid #e8e8e8; vertical-align: top; }}
        tr:hover {{ background: #f0f7ff; }}
        .severity {{ display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 12px; font-weight: bold; }}
        .severity-critical {{ background: #ff4d4f; color: white; }}
        .severity-major {{ background: #faad14; color: white; }}
        .severity-minor {{ background: #52c41a; color: white; }}
        .section {{ margin: 25px 0; padding: 15px; background: #fafafa; border-radius: 6px; }}
        .footer {{ margin-top: 30px; padding-top: 15px; border-top: 1px solid #e8e8e8; font-size: 12px; color: #999; text-align: center; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{data['title']} — 质量检验标准手册</h1>

        <div class="meta">
            <span>📋 文档编号: DG-KB-{workpiece_key.upper()}-001</span>
            <span>📅 更新日期: 2026-07-31</span>
            <span>📂 分类: {data['category']}</span>
            <span>🔖 参考标准: IPC-A-610H / ISO 9001 / GB/T 2828.1</span>
        </div>

        <div class="section">
            <h2>工件概述</h2>
            <p>{data['description']}</p>
            <p><strong>典型应用领域:</strong> {data['applications']}</p>
        </div>

        <div class="section">
            <h2>检测方法概述</h2>
            <p>针对{data['title']}的检测，DefectGuard AI系统采用以下检测方法组合：</p>
            <ul>
                <li><strong>YOLOv8深度学习模型:</strong> 实时目标检测，识别并定位缺陷区域</li>
                <li><strong>OpenCV图像分析:</strong> Canny边缘检测（划痕/裂纹）、暗区分析（凹陷）、纹理方差分析（色差）</li>
                <li><strong>传统精密测量:</strong> 三坐标测量(CMM)、表面粗糙度仪、工业显微镜</li>
                <li><strong>NDT无损检测:</strong> X-ray检测、超声波检测（内部缺陷）</li>
            </ul>
        </div>

        <div class="section">
            <h2>缺陷类型与判定标准总览</h2>
            <table>
                <thead>
                    <tr>
                        <th style="width:18%">缺陷类型</th>
                        <th style="width:10%">严重等级</th>
                        <th style="width:35%">缺陷描述</th>
                        <th style="width:37%">判定标准</th>
                    </tr>
                </thead>
                <tbody>
                    {defect_rows}
                </tbody>
            </table>
        </div>

        <div class="section">
            <h2>抽样方案</h2>
            <p>依据GB/T 2828.1-2012《计数抽样检验程序》确定抽样方案：</p>
            <table>
                <tr><th>检验水平</th><td>一般检验水平II (G-II)</td></tr>
                <tr><th>严重缺陷AQL</th><td>0.65%（Critical类缺陷零接收）</td></tr>
                <tr><th>主要缺陷AQL</th><td>1.0%</td></tr>
                <tr><th>轻微缺陷AQL</th><td>2.5%</td></tr>
                <tr><th>特殊检验</th><td>破坏性试验按S-3特殊检验水平</td></tr>
            </table>
        </div>

        <div class="footer">
            <p>本知识条目由 <strong>DefectGuard AI</strong> 知识库系统管理和维护</p>
            <p>技术架构: ChromaDB向量数据库 + 哈希n-gram Embedding + 语义检索</p>
            <p>© 2026 DefectGuard AI Team. All rights reserved.</p>
        </div>
    </div>
</body>
</html>"""
    return html.encode("utf-8")


def generate_markdown(workpiece_key: str, data: dict) -> bytes:
    """Generate a Markdown knowledge base entry."""
    lines = [
        f"# {data['title']} — 缺陷检测知识库",
        "",
        f"> **分类**: {data['category']} | **文档编号**: DG-KB-{workpiece_key.upper()}-001 | **更新日期**: 2026-07-31",
        "",
        "## 1. 工件概述",
        "",
        data['description'],
        "",
        f"**典型应用**: {data['applications']}",
        "",
        "## 2. 检测方法与技术",
        "",
        "| 方法 | 技术 | 适用缺陷 |",
        "|------|------|----------|",
        "| 视觉检测 | YOLOv8 + OpenCV | 表面缺陷（划痕、凹陷、色差） |",
        "| 尺寸测量 | CMM / 激光扫描 | 尺寸偏差、变形、翘曲 |",
        "| 内部检测 | X-ray / CT | 气孔、缩松、内部裂纹 |",
        "| 无损检测 | 超声波 / 渗透 | 亚表面缺陷、微裂纹 |",
        "| 性能测试 | 拉力试验 / 接触电阻 | 力学性能、电气性能 |",
        "",
        "## 3. 缺陷目录与判定标准",
        "",
        f"以下为{data['title']}的常见缺陷类型、判定标准和改善措施：",
        "",
    ]

    for i, d in enumerate(data['defects'], 1):
        lines += [
            f"### 3.{i} {d['type']} ({d['english']})",
            "",
            f"| 属性 | 内容 |",
            f"|------|------|",
            f"| **严重等级** | {d['severity']} |",
            f"| **缺陷描述** | {d['description']} |",
            f"| **判定阈值** | {d['threshold']} |",
            f"| **根本原因** | {d['root_cause']} |",
            f"| **改善措施** | {d['improvement']} |",
            "",
        ]

    lines += [
        "## 4. 质量等级分类（Class 1-3）",
        "",
        "| 质量等级 | 应用场景 | 缺陷容忍度 |",
        "|----------|----------|------------|",
        "| Class 1 — 通用电子产品 | 消费级产品 | 允许不影响功能的轻微外观缺陷 |",
        "| Class 2 — 专用工业产品 | 工业设备/汽车非安全件 | 要求较高的可靠性和较长的使用寿命 |",
        "| Class 3 — 高可靠性产品 | 航空航天/医疗/汽车安全件 | 零缺陷容忍，100%检测 |",
        "",
        "## 5. 相关标准与规范",
        "",
        "- **IPC-A-610H**: 电子组件的可接受性 (Acceptability of Electronic Assemblies)",
        "- **ISO 9001:2015**: 质量管理体系 — 要求",
        "- **ISO 5817:2014**: 焊接 — 钢、镍、钛及其合金的熔焊接头（束焊除外）— 缺欠质量等级",
        "- **GB/T 2828.1-2012**: 计数抽样检验程序 第1部分: 按接收质量限(AQL)检索的逐批检验抽样计划",
        "- **IATF 16949:2016**: 汽车行业质量管理体系",
        "- **AS9100D**: 航空航天质量管理体系",
        "",
        "## 6. 知识库检索说明",
        "",
        f"本知识条目已通过ChromaDB索引到DefectGuard AI知识库中。在AI助手中询问关于{data['title']}的检测标准、",
        "缺陷判定或改善措施时，Knowledge Agent将自动检索并引用本文档中的相关内容。",
        "",
        "**推荐查询示例**:",
        f"- \"{data['title']}的{data['defects'][0]['type']}如何判定？\"",
        f"- \"{data['defects'][1]['type']}的允许范围是多少？\"",
        f"- \"{data['title']}常见缺陷有哪些？\"",
        "",
        "---",
        "*本文档由 DefectGuard AI 知识库种子脚本自动生成 | Powered by ChromaDB RAG*",
    ]

    return "\n".join(lines).encode("utf-8")


# ── Storage and Indexing ─────────────────────────────────────────────────────

def _extract_text_local(content: bytes, file_type: str) -> str:
    """Extract text content from various file formats (local copy to avoid Celery import)."""
    if file_type in ("txt", "md", "html", "htm"):
        text = content.decode("utf-8", errors="replace")
        if file_type in ("html", "htm"):
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(text, "html.parser")
                for tag in soup(["script", "style", "nav", "footer", "header"]):
                    tag.decompose()
                text = soup.get_text(separator="\n", strip=True)
            except ImportError:
                pass
        return text

    elif file_type == "pdf":
        try:
            import io as _io
            import PyPDF2
            reader = PyPDF2.PdfReader(_io.BytesIO(content))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            return content.decode("utf-8", errors="replace")

    elif file_type == "docx":
        try:
            import io as _io
            from docx import Document
            doc = Document(_io.BytesIO(content))
            paragraphs = []
            for para in doc.paragraphs:
                if para.text.strip():
                    paragraphs.append(para.text)
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        paragraphs.append(row_text)
            return "\n\n".join(paragraphs)
        except ImportError:
            return ""

    elif file_type == "pptx":
        try:
            import io as _io
            from pptx import Presentation
            prs = Presentation(_io.BytesIO(content))
            slides_text = []
            for i, slide in enumerate(prs.slides, 1):
                slide_parts = [f"--- Slide {i} ---"]
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        for para in shape.text_frame.paragraphs:
                            if para.text.strip():
                                slide_parts.append(para.text.strip())
                    if shape.has_table:
                        for row in shape.table.rows:
                            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                            if row_text:
                                slide_parts.append(row_text)
                if len(slide_parts) > 1:
                    slides_text.append("\n".join(slide_parts))
            return "\n\n".join(slides_text)
        except ImportError:
            return ""

    return content.decode("utf-8", errors="replace")

def get_or_create_storage():
    """Get or create local storage instance."""
    from app.core.storage_local import LocalStorage
    storage = LocalStorage()
    # Pre-create knowledge directory
    import os as _os
    _os.makedirs(_os.path.join(storage.base_dir, "knowledge", "2026", "07"), exist_ok=True)
    return storage


async def seed_knowledge_base(clear_first: bool = False):
    """Main entry point: generate all documents and index into knowledge base."""
    from app.core.database import async_session_factory, engine
    # Import all models so Base.metadata knows about them
    import app.models.user  # noqa: F401
    import app.models.inspection  # noqa: F401
    import app.models.defect  # noqa: F401
    import app.models.knowledge_document  # noqa: F401
    import app.models.conversation  # noqa: F401
    import app.models.report  # noqa: F401
    from app.models.base import Base
    from app.models.knowledge_document import KnowledgeDocument, DocumentStatus
    from app.services.knowledge_service import KnowledgeService
    from sqlalchemy import select, delete
    import datetime

    # Initialize database tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables ensured.")

    storage = get_or_create_storage()

    async with async_session_factory() as db:
        # Clear existing if requested
        if clear_first:
            logger.info("Clearing existing knowledge base...")
            ks = KnowledgeService()
            existing = (await db.execute(select(KnowledgeDocument))).scalars().all()
            for doc in existing:
                try:
                    ks.delete_document(doc.uuid)
                except Exception:
                    pass
                try:
                    storage.delete_file(doc.storage_key)
                except Exception:
                    pass
            await db.execute(delete(KnowledgeDocument))
            await db.commit()
            logger.info("Cleared all existing knowledge documents.")

        total_docs = 0
        total_chunks = 0

        ks = KnowledgeService()

        for wp_key, wp_data in WORKPIECE_KNOWLEDGE.items():
            logger.info(f"Generating documents for: {wp_data['title']} ({wp_key})")

            docs_to_generate = []

            # PDF - Quality Standard
            try:
                pdf_bytes = generate_pdf(wp_key, wp_data)
                docs_to_generate.append((
                    f"{wp_data['title']}_检测标准.pdf", "pdf",
                    "application/pdf", pdf_bytes
                ))
            except Exception as e:
                logger.warning(f"  Failed to generate PDF: {e}")

            # DOCX - Inspection SOP
            try:
                docx_bytes = generate_docx(wp_key, wp_data)
                docs_to_generate.append((
                    f"{wp_data['title']}_检测SOP.docx", "docx",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    docx_bytes
                ))
            except Exception as e:
                logger.warning(f"  Failed to generate DOCX: {e}")

            # PPTX - Case Study
            try:
                pptx_bytes = generate_pptx(wp_key, wp_data)
                docs_to_generate.append((
                    f"{wp_data['title']}_缺陷案例分析.pptx", "pptx",
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    pptx_bytes
                ))
            except Exception as e:
                logger.warning(f"  Failed to generate PPTX: {e}")

            # HTML - Reference Manual
            try:
                html_bytes = generate_html(wp_key, wp_data)
                docs_to_generate.append((
                    f"{wp_data['title']}_质量手册.html", "html",
                    "text/html", html_bytes
                ))
            except Exception as e:
                logger.warning(f"  Failed to generate HTML: {e}")

            # Markdown - Knowledge Entry
            try:
                md_bytes = generate_markdown(wp_key, wp_data)
                docs_to_generate.append((
                    f"{wp_data['title']}_知识条目.md", "md",
                    "text/markdown", md_bytes
                ))
            except Exception as e:
                logger.warning(f"  Failed to generate Markdown: {e}")

            # Store and index each document
            for filename, file_type, content_type, content_bytes in docs_to_generate:
                # Generate storage key
                date_str = datetime.datetime.now().strftime("%Y/%m")
                object_key = f"knowledge/{date_str}/{uuid.uuid4()}.{file_type}"

                # Upload to storage
                storage.upload_file(content_bytes, object_key, content_type=content_type)

                # Create DB record
                doc = KnowledgeDocument(
                    filename=filename,
                    title=f"{wp_data['title']} - {filename.rsplit('_', 1)[-1].rsplit('.', 1)[0]}",
                    file_type=file_type,
                    file_size=len(content_bytes),
                    storage_key=object_key,
                    category=wp_data['category'],
                    status=DocumentStatus.PROCESSING,
                    tags=[wp_key, file_type],
                )
                db.add(doc)
                await db.flush()
                await db.refresh(doc)

                # Index into ChromaDB
                try:
                    text = _extract_text_local(content_bytes, file_type)
                    if text.strip():
                        chunk_count = ks.index_document(
                            doc.uuid, text,
                            metadata={
                                "title": doc.title,
                                "filename": filename,
                                "category": wp_data['category'],
                                "file_type": file_type,
                                "workpiece_key": wp_key,
                            },
                        )
                        doc.status = DocumentStatus.INDEXED
                        doc.chunk_count = chunk_count
                        total_chunks += chunk_count
                        logger.info(f"  ✓ {filename}: {chunk_count} chunks indexed")
                    else:
                        doc.status = DocumentStatus.FAILED
                        doc.error_message = "No text extracted"
                        logger.warning(f"  ✗ {filename}: No text extracted")
                except Exception as e:
                    doc.status = DocumentStatus.FAILED
                    doc.error_message = str(e)
                    logger.error(f"  ✗ {filename}: Indexing failed - {e}")

                total_docs += 1

        await db.commit()
        logger.info(f"\n{'='*50}")
        logger.info(f"Knowledge base seeding complete!")
        logger.info(f"  Total documents: {total_docs}")
        logger.info(f"  Total chunks indexed: {total_chunks}")
        logger.info(f"  Collection: defectguard_knowledge @ ./chroma_data")
        logger.info(f"{'='*50}")


async def verify_knowledge_base():
    """Verify the knowledge base by running test queries."""
    from app.services.knowledge_service import KnowledgeService

    ks = KnowledgeService()
    ks._ensure_initialized()

    if ks._collection is None:
        logger.error("ChromaDB collection not available!")
        return

    count = ks._collection.count()
    logger.info(f"\n📊 Knowledge Base Stats: {count} chunks in collection")

    test_queries = [
        "PCB焊点桥接缺陷怎么判定",
        "冲压件毛刺允许范围",
        "注塑件缩痕原因",
        "压铸件气孔检测方法",
        "轴承点蚀等级标准",
        "CNC加工表面粗糙度要求",
        "焊接缺陷未熔合处理",
        "连接器接触电阻标准",
    ]

    logger.info("\n🔍 Running test queries...\n")
    for query in test_queries:
        results = ks.search(query, top_k=3)
        logger.info(f"Query: '{query}'")
        if results:
            for j, r in enumerate(results):
                logger.info(f"  #{j+1} [score={r['score']:.3f}] {r['source'][:40]}...: {r['content'][:80]}...")
        else:
            logger.info(f"  (no results)")
        logger.info("")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Seed DefectGuard AI knowledge base")
    parser.add_argument("--clear", action="store_true", help="Clear existing knowledge base first")
    parser.add_argument("--verify-only", action="store_true", help="Only verify existing knowledge base")
    args = parser.parse_args()

    if args.verify_only:
        asyncio.run(verify_knowledge_base())
    else:
        asyncio.run(seed_knowledge_base(clear_first=args.clear))
        asyncio.run(verify_knowledge_base())
