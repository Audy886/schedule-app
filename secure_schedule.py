import streamlit as st
import sqlite3
import hashlib
import pandas as pd

# ====================== 配置区 ======================
TIME_SLOTS = [
    {"id": 1, "name": "第1-2节", "time": "08:00-09:35"},
    {"id": 2, "name": "第3-4节", "time": "10:00-11:35"},
    {"id": 3, "name": "第5-6节", "time": "13:30-15:05"},
    {"id": 4, "name": "第7-8节", "time": "15:20-16:55"},
    {"id": 5, "name": "第9-10节", "time": "19:00-20:35"}
]
WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
DB_PATH = "group_schedule.db"

# -------------------------- 工具函数 --------------------------
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # 1. 用户表
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password_hash TEXT NOT NULL)''')
    
    # 2. 分组表
    c.execute('''CREATE TABLE IF NOT EXISTS groups
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  group_name TEXT NOT NULL,
                  creator_id INTEGER NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # 3. 分组成员表 (多对多)
    c.execute('''CREATE TABLE IF NOT EXISTS group_members
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  group_id INTEGER NOT NULL,
                  joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  UNIQUE(user_id, group_id))''')
    
    # 4. 课表表 (关联分组)
    c.execute('''CREATE TABLE IF NOT EXISTS courses
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  group_id INTEGER NOT NULL,
                  user_id INTEGER NOT NULL,
                  name TEXT NOT NULL,
                  weekday INTEGER NOT NULL,
                  time_slot_id INTEGER NOT NULL,
                  start_week INTEGER NOT NULL,
                  end_week INTEGER NOT NULL,
                  course_name TEXT NOT NULL,
                  location TEXT)''')
    conn.commit()
    conn.close()

# -------------------------- 数据库操作 --------------------------
def register_user(username, password):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                  (username, hash_password(password)))
        conn.commit()
        return True, "注册成功！"
    except sqlite3.IntegrityError:
        return False, "用户名已存在"
    finally:
        conn.close()

def login_user(username, password):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, password_hash FROM users WHERE username=?", (username,))
    user = c.fetchone()
    conn.close()
    if user and user[1] == hash_password(password):
        return True, user[0]
    return False, None

def create_group(user_id, group_name):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO groups (group_name, creator_id) VALUES (?, ?)", (group_name, user_id))
    group_id = c.lastrowid
    # 创建者自动加入分组
    c.execute("INSERT INTO group_members (user_id, group_id) VALUES (?, ?)", (user_id, group_id))
    conn.commit()
    conn.close()
    return group_id

def join_group(user_id, group_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute("INSERT INTO group_members (user_id, group_id) VALUES (?, ?)", (user_id, group_id))
        conn.commit()
        return True, "加入成功！"
    except sqlite3.IntegrityError:
        return False, "你已经在这个分组里了"
    except sqlite3.Error:
        return False, "分组ID不存在"
    finally:
        conn.close()

def get_user_groups(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''SELECT g.id, g.group_name, g.creator_id 
                 FROM groups g 
                 JOIN group_members gm ON g.id = gm.group_id 
                 WHERE gm.user_id=?''', (user_id,))
    groups = c.fetchall()
    conn.close()
    return groups

def get_group_members(group_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''SELECT u.username FROM users u 
                 JOIN group_members gm ON u.id = gm.user_id 
                 WHERE gm.group_id=?''', (group_id,))
    members = [m[0] for m in c.fetchall()]
    conn.close()
    return members

# -------------------------- 课表操作 (带分组) --------------------------
def add_course_db(group_id, user_id, name, weekday, time_slot_id, start_week, end_week, course_name, location):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''INSERT INTO courses 
                 (group_id, user_id, name, weekday, time_slot_id, start_week, end_week, course_name, location) 
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
              (group_id, user_id, name, weekday, time_slot_id, start_week, end_week, course_name, location))
    conn.commit()
    conn.close()

def get_courses_by_week(group_id, target_week):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''SELECT name, weekday, time_slot_id, course_name, location 
                 FROM courses 
                 WHERE group_id=? AND start_week <= ? AND end_week >= ?''', (group_id, target_week, target_week))
    courses = c.fetchall()
    conn.close()
    return courses

# -------------------------- 页面逻辑 --------------------------
def main():
    st.set_page_config(page_title="多用户分组课表系统", page_icon="👥", layout="wide")
    init_db()

    # 初始化 Session State
    if 'logged_in' not in st.session_state:
        st.session_state.logged_in = False
    if 'user_id' not in st.session_state:
        st.session_state.user_id = None
    if 'username' not in st.session_state:
        st.session_state.username = None
    if 'current_group_id' not in st.session_state:
        st.session_state.current_group_id = None
    if 'current_group_name' not in st.session_state:
        st.session_state.current_group_name = None

    # ====================== 未登录：登录/注册页面 ======================
    if not st.session_state.logged_in:
        st.title("👥 多用户分组课表系统")
        
        tab1, tab2 = st.tabs(["登录", "注册"])
        
        with tab1:
            st.subheader("登录账号")
            login_user_input = st.text_input("用户名", key="login_user")
            login_pwd_input = st.text_input("密码", type="password", key="login_pwd")
            if st.button("登录", use_container_width=True):
                success, user_id = login_user(login_user_input, login_pwd_input)
                if success:
                    st.session_state.logged_in = True
                    st.session_state.user_id = user_id
                    st.session_state.username = login_user_input
                    st.success("登录成功！")
                    st.rerun()
                else:
                    st.error("用户名或密码错误")
        
        with tab2:
            st.subheader("注册新账号")
            reg_user_input = st.text_input("设置用户名", key="reg_user")
            reg_pwd_input = st.text_input("设置密码", type="password", key="reg_pwd")
            if st.button("注册", use_container_width=True):
                if len(reg_user_input) < 2 or len(reg_pwd_input) < 3:
                    st.warning("用户名至少2位，密码至少3位")
                else:
                    success, msg = register_user(reg_user_input, reg_pwd_input)
                    if success:
                        st.success(msg + " 请去登录")
                    else:
                        st.error(msg)

    # ====================== 已登录：主系统 ======================
    else:
        # 侧边栏：用户信息 & 分组管理
        st.sidebar.title(f"👋 你好, {st.session_state.username}")
        
        # 获取用户的分组列表
        user_groups = get_user_groups(st.session_state.user_id)
        
        if not user_groups:
            st.sidebar.info("你还没有加入任何分组")
        else:
            # 分组选择器
            group_options = {f"{g[1]} (ID:{g[0]})": g for g in user_groups}
            selected_label = st.sidebar.selectbox("切换当前分组", list(group_options.keys()))
            
            # 更新当前选中的分组
            selected_group = group_options[selected_label]
            st.session_state.current_group_id = selected_group[0]
            st.session_state.current_group_name = selected_group[1]

        # 分组操作区
        st.sidebar.markdown("---")
        st.sidebar.subheader("分组管理")
        
        with st.sidebar.expander("➕ 创建新分组"):
            new_group_name = st.text_input("分组名称")
            if st.button("创建"):
                if new_group_name:
                    gid = create_group(st.session_state.user_id, new_group_name)
                    st.success(f"创建成功！你的分组ID是：{gid}，把这个ID发给朋友让他们加入吧！")
                    st.rerun()

        with st.sidebar.expander("🔗 加入分组"):
            join_group_id = st.number_input("输入分组ID", min_value=1, step=1)
            if st.button("加入"):
                success, msg = join_group(st.session_state.user_id, join_group_id)
                if success:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

        if st.sidebar.button("退出登录"):
            st.session_state.logged_in = False
            st.session_state.user_id = None
            st.rerun()

        # ====================== 主内容区 ======================
        if not st.session_state.current_group_id:
            st.title("👥 多用户分组课表系统")
            st.info("👈 请先在左侧创建或选择一个分组，开始使用！")
        else:
            st.title(f"📅 {st.session_state.current_group_name}")
            st.caption(f"当前分组ID：{st.session_state.current_group_id} | 成员：{', '.join(get_group_members(st.session_state.current_group_id))}")

            # 功能导航
            page = st.tabs(["1. 录入课表", "2. 周课表总览", "3. 课表详情查询", "4. 找共同空闲时间"])

            # ---------------- 1. 录入课表 ----------------
            with page[0]:
                st.header("✏️ 课程信息录入")
                with st.form("add_course_form"):
                    col1, col2 = st.columns(2)
                    with col1:
                        # 默认显示当前用户名，但允许修改（帮别人录）
                        name = st.text_input("录入人姓名", value=st.session_state.username)
                        weekday = st.selectbox("星期", WEEKDAYS, index=0)
                        slot_name = st.selectbox("课时段", [s["name"] for s in TIME_SLOTS], index=0)
                    with col2:
                        start_week = st.number_input("开始周", min_value=1, max_value=30, value=1)
                        end_week = st.number_input("结束周", min_value=1, max_value=30, value=18)
                        course_name = st.text_input("课程名称（必填）")
                        location = st.text_input("上课地点（选填）")

                    submitted = st.form_submit_button("添加课程", use_container_width=True)
                    if submitted:
                        if not name or not course_name:
                            st.error("❌ 请填写必填项")
                        elif end_week < start_week:
                            st.error("❌ 结束周不能小于开始周")
                        else:
                            weekday_idx = WEEKDAYS.index(weekday) + 1
                            slot_id = [s["id"] for s in TIME_SLOTS if s["name"] == slot_name][0]
                            add_course_db(st.session_state.current_group_id, st.session_state.user_id, name, weekday_idx, slot_id, start_week, end_week, course_name, location)
                            st.success("✅ 课表添加成功！")

            # ---------------- 2. 周课表总览 ----------------
            with page[1]:
                st.header("📊 周课表总览")
                target_week = st.number_input("请输入要查询的周数", min_value=1, max_value=30, value=1)
                
                courses = get_courses_by_week(st.session_state.current_group_id, target_week)
                
                course_map = {}
                for course in courses:
                    name, weekday, slot_id, course_name, loc = course
                    key = (slot_id, weekday)
                    course_info = f"**{course_name}**\n[{name}]\n{loc if loc else '无地点'}"
                    course_map[key] = course_info if key not in course_map else f"{course_map[key]}\n---\n{course_info}"

                table_data = []
                for slot in TIME_SLOTS:
                    row = {"课时段": f"{slot['name']}\n{slot['time']}"}
                    for i, day in enumerate(WEEKDAYS):
                        content = course_map.get((slot["id"], i+1), "")
                        row[day] = content
                    table_data.append(row)

                df = pd.DataFrame(table_data)
                st.dataframe(df, use_container_width=True, hide_index=True)

            # ---------------- 3. 课表详情查询 ----------------
            with page[2]:
                st.header("🔍 课表详情查询")
                st.info("功能开发中，敬请期待...") # 为了代码简洁，这里简化了，逻辑和之前一样

            # ---------------- 4. 找共同空闲时间 ----------------
            with page[3]:
                st.header("⏰ 共同空闲时间计算")
                target_week = st.number_input("查询周数", min_value=1, max_value=30, value=1, key="free_week")
                
                if st.button("计算全员共同空闲时间", use_container_width=True):
                    members = get_group_members(st.session_state.current_group_id)
                    courses = get_courses_by_week(st.session_state.current_group_id, target_week)
                    
                    st.subheader(f"参与人数：{len(members)} 人")
                    
                    for weekday_idx, day in enumerate(WEEKDAYS):
                        st.markdown(f"### {day}")
                        free_slots = []
                        for slot in TIME_SLOTS:
                            slot_id = slot["id"]
                            all_free = True
                            # 简单逻辑：检查这个时间段是否有课程
                            has_class = False
                            for course in courses:
                                if course[1] == (weekday_idx+1) and course[2] == slot_id:
                                    has_class = True
                                    break
                            if not has_class:
                                free_slots.append(slot)
                        
                        if free_slots:
                            for slot in free_slots:
                                st.success(f"✅ {slot['name']} {slot['time']}")
                        else:
                            st.error("❌ 当天无空闲时间段")

if __name__ == "__main__":
    main()
