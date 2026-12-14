// Display preferences for the console (2026-12-08): language (中 / EN) and theme (dark / light), kept in localStorage.
//
// Language: the console's code writes Chinese; this module translates what is SHOWN - text nodes, title/placeholder
// attributes, option labels, the page title and confirm/alert/prompt dialogs - through the dictionary below, as the
// page renders (MutationObserver). Nothing that is sent to the core or written to the data changes: event labels
// (data-evt), form values, participant notes and file names stay as they are. Switching back to 中 restores the
// originals. New Chinese UI text that is not in the dictionary simply shows in Chinese.
//
// Theme: dark is the console's own look; light is the [data-theme="light"] block at the end of app.css, plus the
// twin's scene colours below (background, fog, floor grid, shadow, and the grey of the cart and arms).

// ------------------------------------------------------------------------------------------------ dictionary
// whole strings (trimmed). Composite lines are split at " · " and each part is looked up or matched by PATTERNS.
const EN = {
  // top bar / rails / footer (index.html)
  '连接中…': 'Connecting…', '机器人': 'Robot', '数据': 'Data', '训练': 'Training',
  '停止并收回': 'Stop and fold', '急停': 'E-STOP', '模式': 'Mode', '把当前姿态设为折叠位': 'Set current pose as fold pose',
  '扭矩关闭时把双臂和头摆到折叠位，再点这里': 'With torque off, put both arms and the head in the fold pose, then click here',
  '遥操作': 'Teleoperation', '左臂': 'Left arm', '右臂': 'Right arm', '双臂': 'Both arms', '头部': 'Head',
  '跟随头显': 'Follows headset', '映射': 'Mapping', '关节对应': 'Joint correspondence', '头显': 'Headset',
  '头部重新居中': 'Re-centre head', '录制': 'Recording', '参与者': 'Participant', '场景': 'Scenario', '风格': 'Style',
  '可空': 'optional', '开始录制': 'Start recording', '目标区域': 'Target zone', '未设置': 'Not set', '记录托盘位置': 'Record tray position',
  '把夹爪放在托盘中心、贴近托盘表面后点击；上扭矩前也可以手动摆': 'Put the gripper at the tray centre, close to its surface, then click; before torque-on it can be placed by hand',
  '半径': 'Radius', '到达目标上方': 'Above target', '接收方拿起': 'Receiver picks up', '接收方拿起物体': 'Receiver picks up object',
  '录制时的真实时刻': 'Wall-clock time of the recording', '在机器人上回放': 'Replay on robot', '退出回放': 'Exit replay',
  '实际': 'Measured', '目标': 'Goal',
  // app.js
  '空闲': 'Idle', '保持': 'Hold', '就绪': 'Ready', '收回': 'Fold', '回放中': 'Replaying',
  '上扭矩，保持当前位置': 'Torque on, hold position', '展开到就绪姿态': 'Unfold to ready pose', '开始遥操作': 'Start teleoperation',
  '结束并收回': 'End and fold', '停止回放（原地保持）': 'Stop replay (hold in place)',
  '展开中': 'Unfolding', '收回中': 'Folding', '移到起点': 'Moving to start', '移动中…': 'Moving…',
  '检查舵机电源与USB': 'Check servo power and USB', '等待机器人核心': 'Waiting for robot core',
  '水平': 'Pan', '俯仰': 'Tilt', '肩 · 旋转': 'Shoulder · pan', '肩 · 抬升': 'Shoulder · lift', '肘': 'Elbow',
  '腕 · 俯仰': 'Wrist · pitch', '腕 · 翻转': 'Wrist · roll', '夹爪': 'Gripper',
  '总线 1': 'Bus 1', '总线 2': 'Bus 2', '视频': 'Video',
  '模拟数据': 'Mock data', '等待舵机总线': 'Waiting for servo bus', '机器人核心未运行': 'Robot core not running',
  '机器人核心已连接': 'Robot core connected', '连接断开，重连中…': 'Disconnected, reconnecting…',
  '已连接': 'Connected', '未连接': 'Not connected', '不可用': 'Unavailable',
  '夹爪放到托盘中心、贴近表面后点“记录托盘位置”': 'Put the gripper at the tray centre, close to the surface, then click "Record tray position"',
  '在区域内': 'Inside zone', '在区域外': 'Outside zone', '本条尚未到达': 'Not reached in this take',
  '最终版本': 'Final version', '作废': 'Discarded', '修改 / 重录理由': 'Reason for change / re-take',
  '先在“数据”里给被选中的版本标“最终版本”，这里会自动对应': 'Mark the chosen version as "Final version" in Data first; this links to it automatically',
  '先上扭矩并展开到就绪姿态': 'Torque on and unfold to the ready pose first',
  '电源': 'Power', '市电': 'mains', '电池': 'battery', '硬盘': 'Disk',
  // datapanel.js
  '头部相机': 'Head camera', '左腕相机': 'Left wrist camera', '右腕相机': 'Right wrist camera', '第三人称': 'Third person',
  '左腕': 'Left wrist', '右腕': 'Right wrist', '进行中': 'Running', '完成': 'Done', '失败': 'Failed', '已取消': 'Cancelled',
  '最终版本不唯一': 'Final version not unique', '最终': 'Final', '重复 · 未对应版本': 'Repeat · no matching version',
  '代替最终版本': 'Replaces final', '回放·重建': 'Replay · reconstruction', '回放·原始': 'Replay · original', '已编码': 'Encoded',
  '数据集': 'Datasets', '任务': 'Jobs', '回收站': 'Trash', '导出为数据集': 'Export as dataset', '取消': 'Cancel',
  '还没有录制。在左侧“录制”开始第一条。': 'No recordings yet. Start the first one under "Recording" on the left.',
  '全选': 'Select all', '选择': 'Select', '这条录制已不存在。': 'This recording no longer exists.',
  '事后补标': 'Post-hoc marks', '←/→ 逐帧 · Shift 1 秒 · 点画面放大': '←/→ frame by frame · Shift 1 s · click a view to enlarge',
  '加载中…': 'Loading…', '夹爪开合与本意': 'Gripper cycles and intent', '本意按参与者自述填写': 'Intent follows the participant\'s own account',
  '编码重建': 'Encoded reconstruction', 'Part B / C': 'Part B / C', '事件': 'Events', '点击跳转': 'Click to jump', '标注': 'Annotation',
  '版本': 'Version', '标记': 'Flags', '重复': 'Repeat', '重复的是': 'Repeat of', '被选中的版本号': 'chosen version number',
  '例外': 'Exception', '仅当选中那一遍不能用（录制故障或未完成放置）时使用，理由里写明原因': 'Only when the chosen take cannot be used (recording fault or placement not finished); give the reason',
  '理由': 'Reason', '备注': 'Note', '保存': 'Save', '移到回收站': 'Move to trash',
  '跳到夹爪张开': 'Jump to gripper open', '在第三人称画面上停到接收方拿起物体的那一帧，再点“标记当前帧”': 'Stop the third-person view at the frame where the receiver picks up the object, then click "Mark current frame"',
  '自动': 'Auto', '手动': 'Manual', '补标': 'Post-hoc',
  '编码规则冻结之前，不对正式参与者的录制编码，也不显示重建结果（研究线 11-25）。现在只录制和补标。': 'Until the coding rules are frozen, formal participants\' recordings are not encoded and no reconstruction is shown (research line 11-25). Record and mark only.',
  '总时长': 'Total duration', '停顿': 'Pauses', '路径': 'Path', '最大高度': 'Max height',
  '读取报告失败': 'Could not read the report', '还没有编码。生成后可在机器人上回放重建。': 'Not encoded yet. Once generated, the reconstruction can be replayed on the robot.',
  '重新生成编码': 'Re-generate encoding', '生成编码重建': 'Generate encoded reconstruction', '回放原始指令并录制': 'Replay original commands and record',
  '回放编码重建并录制': 'Replay reconstruction and record',
  '回放需要机器人处于“就绪”（已展开）状态；两种回放会各自生成一条带“回放”标签的录制。': 'Replay needs the robot in "Ready" (unfolded); each replay creates its own recording tagged "Replay".',
  '已加入任务，完成后重新打开这条录制查看结果。': 'Added as a job. Re-open this recording when it is done to see the result.',
  '开始前': 'Before start', '结束后': 'After end', '待确认': 'To confirm', '未分类': 'Unclassified',
  '本意未填': 'Intent not set', '有意': 'Intended', '可能有意': 'Probably intended', '不确定': 'Unsure', '无意': 'Unintended',
  '也满足“抓起”的两个阈值，需人工确认': 'Also meets both "grasp" thresholds; confirm by hand',
  '可能是换手（不止一个候选），需人工确认': 'Possibly a handover (more than one candidate); confirm by hand',
  '另一只手运送物品时，这只手也闭合并移动，需人工确认': 'Closed and moving while the other arm carried the object; confirm by hand',
  '人工判定（理由见 encoding.json）': 'Set by hand (reason in encoding.json)', '人工选定（理由见 encoding.json）': 'Chosen by hand (reason in encoding.json)',
  '编码规则冻结后，这里列出每次夹爪开合；现在可以先在“其他时间段”标注。': 'Once the coding rules are frozen, every gripper cycle is listed here; for now, use "Other spans".',
  '生成编码重建后，这里列出每次夹爪开合。': 'After generating the encoded reconstruction, every gripper cycle is listed here.',
  '找不到唯一的“抓起 / 放下”。请在下面选出运送物品的那一次（设为抓起，必要时再设放下），需写理由。': 'No single "grasp / release" found. Choose the cycle that carried the object below (set as grasp, and release if needed), with a reason.',
  '编码未完成：物品没有进入放置区上方。请在“分界与首尾裁剪”中设置到达托盘上方的时刻。': 'Encoding incomplete: the object never entered the space above the placement zone. Set "Above tray" under "Boundaries and trim".',
  '录制结束时仍闭合': 'Still closed when the recording ended', '依据：原话 / 段落号': 'Evidence: quote / paragraph no.',
  '判为开合': 'Mark as cycle', '设为抓起': 'Set as grasp', '设为放下': 'Set as release',
  '转向接收方': 'Turns to receiver', '手臂静止': 'Arms still', '回到操作': 'Back to task', '其他': 'Other',
  '开头即朝向接收方': 'Facing receiver from the start', '示范开始时头部已朝向接收方': 'The head already faced the receiver when the demonstration began',
  '从平视低头回到操作区，不需标本意': 'Looks down from level gaze back to the work area; no intent needed',
  '完成上面的判定、编码成功后，这里会列出头部动作。': 'Once the decisions above are made and encoding succeeds, head movements are listed here.',
  '时间段': 'Span', '删除': 'Delete', '其他时间段': 'Other spans', '未标注': 'Not marked', '已标注': 'Marked',
  '不属于某次开合的片段，如抖动、蹭桌面。依次取起点、终点，再添加并选本意。': 'Spans that belong to no gripper cycle, such as jitter or brushing the table. Take a start and an end, add, then choose the intent.',
  '取当前帧': 'take current frame', '添加': 'Add', '分界与首尾裁剪': 'Boundaries and trim', '未调整': 'Unchanged',
  '当前帧之前不编码：标定、熟悉操作或参与者说不算的尝试': 'Nothing before the current frame is encoded: calibration, warm-up, or attempts the participant said do not count',
  '设为开始': 'Set as start', '物品到达托盘上方（Approach → Place）': 'Object above the tray (Approach → Place)', '到达托盘上方': 'Above tray',
  '当前帧之后不编码：动作完成后的多余部分': 'Nothing after the current frame is encoded: extra motion after the action',
  '设为结束': 'Set as end', '开始': 'Start', '结束': 'End', '恢复自动': 'back to auto',
  '删除这个时间段的标注？修改记录会保留。': 'Delete the annotation of this span? The change log is kept.',
  '这条录制没有事件。': 'This recording has no events.', '移到这里的录制可以恢复，不会自动清除。': 'Recordings moved here can be restored; nothing is deleted automatically.',
  '恢复': 'Restore', '回收站是空的。': 'Trash is empty.', '导出为训练数据集': 'Export as training dataset', '名称': 'Name', '手臂': 'Arms',
  '相机': 'Cameras', '开始导出': 'Start export', '包含': 'Included',
  '还没有数据集。在“录制”里勾选几条，点“导出为数据集”。': 'No datasets yet. Tick some recordings under "Recording" and click "Export as dataset".',
  '这个数据集已不存在。': 'This dataset no longer exists.', '步数': 'Steps', '试跑 2千': 'Trial 2k', '2万': '20k', '10万': '100k', '批大小': 'Batch',
  '显存 6 GB：三路相机用 4，一到两路可用 8。2万步约 2 小时，10万步约一晚；结束后自动离线检验。': '6 GB GPU memory: use 4 with three cameras, 8 with one or two. 20k steps ≈ 2 h, 100k ≈ overnight; checked offline automatically afterwards.',
  '开始训练': 'Start training', '这个数据集的训练': 'Training runs on this dataset', '训练曲线': 'Training curves',
  '导出与训练': 'Exports and training', '还没有任务。': 'No jobs yet.', '没有改动': 'No changes',
  '取消这个任务？导出到一半的数据集会被删除；训练停在当前进度。': 'Cancel this job? A half-exported dataset is deleted; training stops where it is.',
  // playback.js
  '点击放大 / 再次点击还原': 'Click to enlarge / click again to restore',
  // event log and HUD lines sent by the core (core.py), fixed ones
  '两只手臂太近，已停住；把手分开即可': 'Arms too close, stopped; move your hands apart',
  '停止，收回折叠位': 'Stopped, folding', '只能在空闲或保持状态下记录折叠位': 'The fold pose can only be recorded in Idle or Hold',
  '只能在空闲时切换手臂': 'Arms can only be switched in Idle', '头部已重新居中': 'Head re-centred', '已上扭矩，保持当前位置': 'Torque on, holding position',
  '已到就绪姿态': 'Ready pose reached', '已更新这条录制的标注': 'Annotation of this recording updated',
  '开始遥操作（握把移动手臂，扳机合夹爪）': 'Teleoperation started (grip moves the arm, trigger closes the gripper)',
  '录制已保存': 'Recording saved', '找不到这条录制': 'Recording not found',
  '折叠位已记录（以后“停止并收回”都回到这个姿态）': 'Fold pose recorded ("Stop and fold" returns to it from now on)',
  '提示：录制中的部分手臂当前未上扭矩，这部分不回放': 'Note: some recorded arms have no torque now; that part is not replayed',
  '无法设置目标区域：没有找到机器人模型（URDF）': 'Cannot set the target zone: robot model (URDF) not found',
  '无法设置目标区域：读不到该手臂的关节': 'Cannot set the target zone: that arm\'s joints cannot be read',
  '机器人核心已连接两条总线，全部扭矩关闭': 'Robot core connected to both buses, all torque off',
  '正在移动，请稍候或急停': 'Moving, please wait or use E-STOP', '注意：本条录制仍按开始录制时的目标区域判定': 'Note: this take is still judged by the target zone set when it started',
  '目标区域已清除': 'Target zone cleared', '碰到阻挡，已停住；往回收即可': 'Blocked, stopped; pull back to continue',
  '记录折叠位失败：有关节读不到': 'Could not record the fold pose: some joints cannot be read',
  '跟踪误差过大，已停止': 'Tracking error too large, stopped', '这条录制没有可回放的关节数据': 'This recording has no joint data to replay',
  '连不上舵机总线：请检查驱动板12V电源，并在驱动板一端拔插USB': 'Cannot reach the servo bus: check the 12 V supply of the driver board and re-plug its USB',
};

// [regex on a whole part, replacement] - for parts that carry numbers or names
const PATTERNS = [
  [/^录制中 · 第 (\d+) 条$/, 'Recording · take $1'],
  [/^第 (\d+) 条$/, 'take $1'],
  [/^(\d+) 秒$/, '$1 s'], [/^([\d.]+) 秒$/, '$1 s'],
  [/^上一条：第 (\d+) 条$/, 'Last: take $1'],
  [/^最终版本的重复$/, 'Repeat of final'], [/^最终版本的重复 · v(\d+)$/, 'Repeat of final · v$1'], [/^未找到最终版本$/, 'final not found'],
  [/^(左臂|右臂) · 半径 (\d+) cm$/, (m, a, r) => `${a === '左臂' ? 'Left arm' : 'Right arm'} · radius ${r} cm`],
  [/^距中心 ([\d.]+) cm$/, '$1 cm from centre'], [/^高 ([\d.-]+) cm$/, 'height $1 cm'],
  [/^本条 (.+) 已到达$/, 'reached at $1'],
  [/^(\d+) 条录制$/, '$1 recordings'], [/^剩余 ([\d.]+) GB$/, '$1 GB free'], [/^已选 (\d+) 条$/, '$1 selected'],
  [/^风格 (.+)$/, 'style $1'], [/^(\d+) 路视频$/, '$1 cameras'],
  [/^(\d+)月(\d+)日$/, (m, mo, d) => `${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+mo - 1]} ${d}`],
  [/^已修改 (\d+) 次$/, 'edited $1×'],
  [/^重复 v(\d+)$/, 'Repeat v$1'],
  [/^基函数 (\d+) 个\/段$/, '$1 basis functions per phase'],
  [/^手臂关节平均重建误差 ([\d.]+)°$/, 'mean arm-joint reconstruction error $1°'], [/^左为原始，右为重建$/, 'left original, right reconstruction'],
  [/^(\d+) 次 ([\d.]+) s$/, '$1× $2 s'],
  [/^人工调整 (\d+) 次（见 encoding\.json）$/, '$1 manual edits (see encoding.json)'], [/^人工调整 (\d+) 次$/, '$1 manual edits'],
  [/^(抓起 \/ 放下|抓起|换手 → 放下|换手|开合|待确认)( · (.+))?$/, (m, k, _, rest) => {
    const K = { '抓起 / 放下': 'Grasp / release', '抓起': 'Grasp', '换手 → 放下': 'Handover → release', '换手': 'Handover', '开合': 'Cycle', '待确认': 'To confirm' };
    return K[k] + (rest ? ' · ' + rest.split(' · ').map(tr1).join(' · ') : '');
  }],
  [/^左$/, 'L'], [/^右$/, 'R'],
  [/^闭合 ([\d.]+) s$/, 'closed $1 s'], [/^移动 (\d+) cm$/, 'moved $1 cm'],
  [/^闭合 ([\d.]+) s，但只移动 (\d+) cm，需人工确认$/, 'Closed $1 s but moved only $2 cm; confirm by hand'],
  [/^([\d.]+) s 内移动了 (\d+) cm，需人工确认$/, 'Moved $2 cm in only $1 s; confirm by hand'],
  [/^本意已填 (\d+) \/ (\d+)$/, 'intent set $1 / $2'],
  [/^(抓起|换手|开合|待确认|头部事件|转向接收方|手臂静止时) (\d+)$/, (m, k, n) => `${{ '抓起': 'Grasp', '换手': 'Handover', '开合': 'Cycles', '待确认': 'To confirm', '头部事件': 'Head events', '转向接收方': 'Turns to receiver', '手臂静止时': 'With arms still' }[k]} ${n}`],
  [/^头部$/, 'Head'], [/^头部 · (.+)$/, (m, r) => 'Head · ' + r.split(' · ').map(tr1).join(' · ')],
  [/^转动 水平 ([\d.-]+)° · 俯仰 ([\d.-]+)°$/, 'turn pan $1° · tilt $2°'], [/^转动 水平 ([\d.-]+)°$/, 'turn pan $1°'],
  [/^水平 ([+\d.-]+)°$/, 'pan $1°'], [/^俯仰 ([+\d.-]+)°$/, 'tilt $1°'],
  [/^(\d+) 段$/, '$1 spans'],
  [/^起点 (.+)$/, (m, v) => `Start ${tr1(v)}`], [/^终点 (.+)$/, (m, v) => `End ${tr1(v)}`],
  [/^(开始|到达托盘上方|结束) ([\d:.]+)$/, (m, k, v) => `${tr1(k)} ${v}`],
  [/^取当前帧 (.+)，每次需写理由。只裁首尾，原始录制不变。$/, 'Takes the current frame $1; each change needs a reason. Only the head and tail are trimmed; the original recording is unchanged.'],
  [/^已标在 (.+)$/, 'marked at $1'], [/^改为当前帧 (.+)$/, 'Move to current frame $1'], [/^标记当前帧 (.+)$/, 'Mark current frame $1'],
  [/^改为当前帧$/, 'Move to current frame'], [/^标记当前帧$/, 'Mark current frame'],
  [/^(\d+) 条录制 · 存到机载端 ~\/fmp_datasets\/$/, '$1 recordings · saved on the robot laptop in ~/fmp_datasets/'],
  [/^(\d+) 个数据集$/, '$1 datasets'], [/^(\d+) 条$/, '$1 recordings'], [/^(\d+) 帧$/, '$1 frames'],
  [/^导出于 (.+)$/, 'exported $1'], [/^来源（(\d+)）$/, 'Sources ($1)'],
  [/^已保存 (\d+) 项$/, 'Saved $1 fields'],
  [/^已保存、等编码完成后生效的决定：(.+)$/, 'Saved decisions, applied once encoding succeeds: $1'],
  [/^编码未完成：(.+)$/, 'Encoding incomplete: $1'],
  [/^失败：(.+)$/, 'Failed: $1'], [/^保存失败：(.+)$/, 'Save failed: $1'], [/^删除失败：(.+)$/, 'Delete failed: $1'], [/^恢复失败：(.+)$/, 'Restore failed: $1'],
  // dialogs
  [/^把双臂和头部现在的姿态记录为折叠位？\n以后“停止并收回”都会回到这个姿态。$/, 'Record the current pose of both arms and the head as the fold pose?\n"Stop and fold" will always return to it.'],
  [/^用夹爪当前位置替换已记录的托盘位置？$/, 'Replace the recorded tray position with the current gripper position?'],
  [/^让机器人回放 #(\d+) (.+) v(\d+)？\n机器人会先移到这条录制的起始姿态，再按原速重放。请确认手臂周围没有人和障碍物。$/s,
    'Replay #$1 $2 v$3 on the robot?\nThe robot first moves to the start pose of this recording, then replays at the original speed. Make sure nobody and nothing is near the arms.'],
  [/^让机器人回放 #(\d+) 的(编码重建|原始指令)并录制？\n机器人会先移到起始姿态，再按原速执行。请确认手臂周围没有人和障碍物。$/s,
    (m, n, w) => `Replay the ${w === '编码重建' ? 'encoded reconstruction' : 'original commands'} of #${n} on the robot and record it?\nThe robot first moves to the start pose, then runs at the original speed. Make sure nobody and nothing is near the arms.`],
  [/^这是最终版本“重复的那一遍”。按研究线规定，它只做离线编码，不上真机、不进 Part C。\n仍要在机器人上回放吗？（例如只是测试）$/s,
    'This is the "repeat" of a final version. By the research-line rule it is only encoded offline, never replayed on the robot and not used in Part C.\nReplay it on the robot anyway (e.g. just a test)?'],
  [/^(.+)\n请写理由（会记入 encoding\.json）：$/s, (m, w) => `${tr1(w)}\nGive a reason (written to encoding.json):`],
  [/^把第 (\d+) 次判为“开合”（不是运送物品的那一次）$/, 'Mark #$1 as a "cycle" (not the one that carried the object)'],
  [/^把第 (\d+) 次设为“抓起”（物品第一次被夹住并运送）$/, 'Set #$1 as "grasp" (the object is first held and carried)'],
  [/^把第 (\d+) 次的张开设为“放下”（物品最后一次在放置区内松开）$/, 'Set the opening of #$1 as "release" (the object is last let go inside the placement zone)'],
  [/^撤销人工设定的“(.+)”，恢复程序自动识别（(.+)）$/, (m, k, w) => `Withdraw the manual "${tr1(k)}" and return to automatic detection (${{ '物品进入放置区上方': 'object enters the space above the placement zone', '开始移动': 'motion starts', '回到休息姿态': 'back to rest pose' }[w] || w})`],
  [/^把 (.+) 设为动作开始，之前的部分不编码（只裁开头：标定、熟悉操作或参与者说不算的尝试）$/, 'Set $1 as the start of the action; nothing before it is encoded (head trim only: calibration, warm-up, or attempts the participant said do not count)'],
  [/^把 (.+) 设为“到达托盘上方”（Approach → Place 的分界）$/, 'Set $1 as "Above tray" (the Approach → Place boundary)'],
  [/^把 (.+) 设为动作结束，之后的部分不编码（只裁结尾：动作完成后的多余部分）$/, 'Set $1 as the end of the action; nothing after it is encoded (tail trim only: extra motion after the action)'],
  [/^删除“(.+)”的补标？修改记录会保留。$/, (m, k) => `Delete the post-hoc mark "${tr1(k)}"? The change log is kept.`],
  [/^把 #(\d+) (.+) v(\d+) 移到回收站？之后可以在回收站恢复。$/, 'Move #$1 $2 v$3 to trash? It can be restored from the trash later.'],
  // core event log with variables (core.py): the variable part is looked up too
  [/^事件：(.+)$/, (m, r) => `Event: ${tr(r)}`],
  [/^双臂距离保护：(.+)，停在当前目标$/, 'Arm distance guard: $1, holding the current target'],
  [/^命令 (\S+) 出错：(.+)$/, 'Command $1 failed: $2'],
  [/^回放中跟踪误差超过 40°（(.*)$/, 'Tracking error over 40° during replay ($1'], [/^跟踪误差超过 40°（(.*)$/, 'Tracking error over 40° ($1'],
  [/^场次：(.+)$/, 'Session: $1'], [/^手臂：(.+)$/, (m, r) => `Arms: ${tr(r)}`],
  [/^开始回放(.*)$/, (m, r) => `Replay started${tr(r)}`], [/^开始录制(.*)$/, (m, r) => `Recording started${tr(r)}`], [/^结束录制(.*)$/, (m, r) => `Recording ended${tr(r)}`],
  [/^当前模式下不能执行：(.+)$/, 'Not allowed in the current mode: $1'],
  [/^接触保护：(.+) 停在当前位置$/, 'Contact guard: $1 stopped in place'],
  [/^目标区域已记录（(.+)$/, (m, r) => `Target zone recorded (${tr(r)}`], [/^目标区域：半径 (.+)$/, 'Target zone: radius $1'],
  [/^视频录制未启动：(.+)$/, 'Video recording not started: $1'], [/^遥操作日志：(.+)$/, 'Teleop log: $1'],
  [/^：第 (\d+) 条(.*)$/, (m, n, r) => `: take ${n}${tr(r)}`], [/^ · 第 (\d+) 条(.*)$/, (m, n, r) => ` · take ${n}${tr(r)}`],
  [/^#(\d+) 判为开合$/, '#$1 as cycle'],
  [/^(抓起|放下) #(\d+)$/, (m, k, n) => `${k === '抓起' ? 'grasp' : 'release'} #${n}`],
];

const CJK = /[　-〿一-鿿＀-￯]/;
function tr1(s) {
  if (!s || !CJK.test(s)) return s;
  const t = s.trim();
  if (EN[t] != null) return s.replace(t, EN[t]);
  for (const [re, rep] of PATTERNS) if (re.test(t)) return s.replace(t, t.replace(re, rep));
  return null;
}
// a whole string: exact / pattern first, else part by part around " · ", "、", "；" and line breaks
export function tr(s) {
  if (!s || !CJK.test(s)) return s;
  const whole = tr1(s);
  if (whole != null) return whole;
  for (const sep of ['\n', ' · ', '；', '、']) {
    if (s.includes(sep)) return s.split(sep).map((p) => (CJK.test(p) ? (tr1(p) ?? tr(p)) : p)).join(sep === '、' ? ', ' : sep === '；' ? '; ' : sep);
  }
  // "中文 <number>" leftovers such as "开合 3" or "电源 市电 80%": translate word by word where known
  return s.replace(/[一-鿿][一-鿿 · /（）“”]*[一-鿿）”]|[一-鿿]/g, (w) => EN[w] ?? w);
}

// ------------------------------------------------------------------------------------------------ language
const SKIP = 'input, textarea, script, style, .row-note, .mono, [data-no-tr]';
const orig = new WeakMap();  // node -> original Chinese text (text nodes) / { attr: value } (elements)
let lang = localStorage.getItem('fmp_lang') === 'zh' ? 'zh' : 'en';

// Only ever write when the translation CHANGES the value: setAttribute / nodeValue with the same value still queues a
// mutation, and the observer would call itself forever (2026-12-08: the data panel froze in English - its tooltips
// carry the researcher's own Chinese reasons, which have no translation). `seen` also remembers what was last
// written or left alone, so a node is not processed again until the page itself changes it.
const seen = new WeakMap();  // node -> value last handled (text node) / { attr: value } (element)
function trText(n) {
  const v = n.nodeValue;
  if (seen.get(n) === v || !CJK.test(v) || n.parentElement?.closest(SKIP)) return;
  const out = tr(v);
  if (out !== v) { orig.set(n, v); n.nodeValue = out; }
  seen.set(n, out);
}
function trAttrs(el) {
  if (!el.getAttribute) return;
  for (const a of ['title', 'placeholder', 'aria-label']) {
    const v = el.getAttribute(a);
    if (!v || !CJK.test(v)) continue;
    const s = seen.get(el) || {};
    if (s[a] === v) continue;
    const out = tr(v);
    if (out !== v) { const o = orig.get(el) || {}; o[a] = v; orig.set(el, o); el.setAttribute(a, out); }
    s[a] = out; seen.set(el, s);
  }
}
function walk(root) {
  if (root.nodeType === 3) return trText(root);
  if (root.nodeType !== 1 || root.matches?.('script, style')) return;
  trAttrs(root);
  const it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let n = it.nextNode(); n; n = it.nextNode()) (n.nodeType === 3 ? trText(n) : trAttrs(n));
}
const obs = new MutationObserver((list) => {
  if (lang !== 'en') return;
  for (const m of list) {
    if (m.type === 'characterData') trText(m.target);
    else if (m.type === 'attributes') trAttrs(m.target);
    else m.addedNodes.forEach(walk);
  }
});
function restore(root) {
  const it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let n = it.nextNode(); n; n = it.nextNode()) {
    const o = orig.get(n);
    if (o == null) continue;
    if (n.nodeType === 3) n.nodeValue = o; else for (const [a, v] of Object.entries(o)) n.setAttribute(a, v);
    orig.delete(n); seen.delete(n);
  }
}
// dialogs: the question is translated, the answer is passed through untouched
for (const fn of ['alert', 'confirm', 'prompt']) {
  const f = window[fn].bind(window);
  window[fn] = (msg, ...rest) => f(lang === 'en' ? tr(String(msg ?? '')) : msg, ...rest);
}
const TITLE_ZH = document.title;
function setLang(l) {
  lang = l === 'en' ? 'en' : 'zh';
  localStorage.setItem('fmp_lang', lang);
  document.documentElement.lang = lang === 'en' ? 'en' : 'zh';
  if (lang === 'en') { walk(document.body); document.title = 'XLeRobot console'; } else { restore(document.body); document.title = TITLE_ZH; }
  document.querySelectorAll('#ui-lang button').forEach((b) => b.classList.toggle('on', b.dataset.v === lang));
  themeTitle();
}

// ------------------------------------------------------------------------------------------------ theme
const THEMES = {
  dark: { bg: '#0a0c0f', grid: null, hemiGround: '#0b0d10', shadow: 0.42, body: '#a9aeb5', frame: '#2a2f35' },
  // light, in value layers: floor lightest, arms/head light grey (the subject), cart darker grey (anchors the figure)
  light: { bg: '#eef1f4', grid: ['#c9d0d7', '#d6dce2'], hemiGround: '#c9cfd6', shadow: 0.3, body: '#b3bac2', frame: '#565e67' },
};
let theme = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
let parts = null, gridOrig = null;
function themeTitle() {
  const b = document.querySelector('#ui-theme');
  if (b) b.title = lang === 'en' ? (theme === 'dark' ? 'Switch to light' : 'Switch to dark') : (theme === 'dark' ? '切换到浅色' : '切换到深色');
}
function tintTwin() {
  const tw = window.__twin;
  if (!tw) return false;
  const c = THEMES[theme], { THREE, scene, robot } = tw;
  scene.background = new THREE.Color(c.bg);
  if (scene.fog) scene.fog.color.set(c.bg);
  scene.traverse((o) => {
    if (o.isHemisphereLight) o.groundColor.set(c.hemiGround);
    if (o.material?.isShadowMaterial) o.material.opacity = c.shadow;
    if (o.type === 'PolarGridHelper') {  // floor rings: vertex colours, recoloured in place
      const col = o.geometry.attributes.color;
      if (!gridOrig) gridOrig = col.array.slice();
      if (!c.grid) col.array.set(gridOrig);
      else { const a = new THREE.Color(c.grid[0]), b = new THREE.Color(c.grid[1]); for (let i = 0; i < col.count; i++) (i % 4 < 2 ? a : b).toArray(col.array, i * 3); }
      col.needsUpdate = true;
    }
  });
  // twin.js colours: BODY #a9aeb5 (arms, head) and FRAME #2a2f35 (cart, base plates); userData.base is what twin.js
  // restores after a hover highlight, so it is swapped with the colour
  if (!parts) {
    parts = { body: [], frame: [] };
    robot.traverse((o) => {
      if (!o.isMesh || !o.userData.base?.isColor) return;
      const h = o.userData.base.getHex();
      if (h === 0xa9aeb5) parts.body.push(o); else if (h === 0x2a2f35) parts.frame.push(o);
    });
  }
  for (const [list, hex] of [[parts.body, c.body], [parts.frame, c.frame]]) {
    for (const m of list) { m.userData.base = new THREE.Color(hex); if (!m.material.emissive || m.material.emissive.getHex() === 0) m.material.color.set(hex); }
  }
  return true;
}
function setTheme(t) {
  theme = t === 'light' ? 'light' : 'dark';
  localStorage.setItem('fmp_theme', theme);
  document.documentElement.dataset.theme = theme;
  themeTitle();
  if (!tintTwin()) { const id = setInterval(() => { if (tintTwin()) clearInterval(id); }, 300); }
}

// ------------------------------------------------------------------------------------------------ start
document.querySelectorAll('#ui-lang button').forEach((b) => b.addEventListener('click', () => setLang(b.dataset.v)));
document.querySelector('#ui-theme')?.addEventListener('click', () => setTheme(theme === 'dark' ? 'light' : 'dark'));
obs.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['title', 'placeholder', 'aria-label'] });
setLang(lang);
setTheme(theme);
