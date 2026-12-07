; TonyDash学习终端 Beta 1.5 installer (NSIS 3 / Unicode)
Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "Sections.nsh"

!define APP_NAME "TonyDash学习终端"
!define APP_VERSION "Beta 1.5"
!define APP_EXE "TonyDash学习终端-Beta1.5.exe"
!define APP_SRC "..\release\TonyDash学习终端-Beta1.5"
!define APP_ICON "..\assets\app.ico"
!define APP_README "..\README.md"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\TonyDash学习终端"
!define OLD_KEY "Software\TonyDash学习终端"

Var DirSuggested ; 目录页的 TonyDash_StudyOS 默认建议只给一次

Name "${APP_NAME} ${APP_VERSION}"
OutFile "..\release\TonyDash学习终端-Beta1.5-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\TonyDash学习终端"
InstallDirRegKey HKCU "${OLD_KEY}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ShowInstDetails show
ShowUninstDetails show
BrandingText "${APP_NAME} · ${APP_VERSION}"
VIProductVersion "1.5.0.0"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "ProductVersion" "1.5.0.0"
VIAddVersionKey "CompanyName" "xiaoyan2007"
VIAddVersionKey "FileDescription" "${APP_NAME} 安装程序"
VIAddVersionKey "FileVersion" "1.5.0.0"
VIAddVersionKey "LegalCopyright" "© 2026 xiaoyan2007"

!define MUI_ABORTWARNING
!define MUI_ICON "${APP_ICON}"
!define MUI_UNICON "${APP_ICON}"
!define MUI_WELCOMEPAGE_TITLE "欢迎安装 ${APP_NAME}"
!define MUI_WELCOMEPAGE_TEXT "本向导将把 ${APP_NAME} ${APP_VERSION} 安装到你的电脑。$\r$\n$\r$\n安装包已内置 Python、Qt 与运行库，目标电脑不需要另外安装 Python 或开发环境。$\r$\n$\r$\n点击“下一步”继续。"
!define MUI_LICENSEPAGE_TEXT_TOP "请阅读以下用户协议。继续安装表示你接受协议内容。"
!define MUI_COMPONENTSPAGE_TEXT_TOP "请选择要创建的快捷方式与启动选项。两项都可以随时更改。"
!define MUI_DIRECTORYPAGE_TEXT_TOP "请选择 ${APP_NAME} 的安装位置。"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "运行 ${APP_NAME}"
!define MUI_FINISHPAGE_LINK "查看项目主页"
!define MUI_FINISHPAGE_LINK_LOCATION "https://github.com/xiaoyan2007"

!insertmacro MUI_PAGE_WELCOME
Page custom fn_UpgradePage fn_UpgradeLeave
!insertmacro MUI_PAGE_LICENSE "EULA.rtf"
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_PAGE_CUSTOMFUNCTION_PRE fn_DirPre
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"

Function .onInit
  SetShellVarContext current
  ; ---- 旧版本检测：$R9 保存检测到的旧版本号，空字符串表示没找到 ----
  ; 先查 64 位视图（应用是 64 位打包），再查 32 位视图，最后退回默认安装目录
  ReadRegStr $R9 HKCU64 "${UNINST_KEY}" "DisplayVersion"
  StrCmp $R9 "" try32
  StrCmp $R9 "0" try32
  Goto oldfound
  try32:
    ReadRegStr $R8 HKCU32 "${UNINST_KEY}" "DisplayVersion"
    StrCmp $R8 "" tryfile
    StrCmp $R8 "0" tryfile
    StrCpy $R9 $R8
    Goto oldfound
  tryfile:
    ${If} ${FileExists} "$LOCALAPPDATA\Programs\${APP_NAME}\Uninstall.exe"
      StrCpy $R9 "未知版本"
    ${Else}
      StrCpy $R9 ""
    ${EndIf}
  oldfound:
FunctionEnd

Function un.onInit
  SetShellVarContext current
FunctionEnd

Function fn_UpgradePage
  ; 找不到旧版本时本页为空，等于把升级提示藏起来
  StrCmp $R9 "" skip_page
  ; 注意：必须用 MessageBox 的跳转标签分流，不能 Pop 出返回值再比较字符串——
  ; MB_YESNO 压栈的是 IDYES=6 / IDNO=7（数字），拿它和 "Yes" 比较永远不相等，
  ; 结果点「是」「否」都会走到 Quit 立即结束安装（Beta 1.5 安装包的实际 bug）。
  MessageBox MB_YESNO "检测到本机已安装旧版本 ${APP_NAME} $R9。是否覆盖安装？覆盖会替换旧版本程序；你的课表、考试与待办、单词本数据保存在 %APPDATA%\CampusPlanner，不会被删除。" /SD IDYES IDYES overwrite_yes
  MessageBox MB_OK "已取消安装。"
  ; 用户点「否」：按协议约定取消安装
  Quit
  overwrite_yes:
  skip_page:
  ; 本页只承载弹窗、没有任何界面控件，必须 Abort 跳过，否则会显示一页空白
  Abort
FunctionEnd

Function fn_UpgradeLeave
FunctionEnd

Function fn_DirPre
  ; 目录页显示前：若默认目录非空、也不是旧版本安装目录，
  ; 则把默认安装位置建议为 <所选目录>\TonyDash_StudyOS，避免把文件散落进非空目录。
  ; 只建议一次（Back→Next 不重复调整）；用户在目录页手动改过的路径以用户为准。
  StrCmp $INSTDIR "" dpre_done
  StrCmp $DirSuggested "1" dpre_done
  StrCpy $DirSuggested "1"
  ; 含我们卸载器的目录 = 旧版本安装位置，保持原目录执行覆盖安装
  IfFileExists "$INSTDIR\Uninstall.exe" dpre_done
  Push $R0
  Push $R1
  Push $R2
  ; 统一去掉结尾反斜杠（用户手输 D:\ 之类，避免拼出双斜杠）
  StrCpy $R2 "$INSTDIR" 1 -1
  StrCmp $R2 "\" 0 dpre_notslash
  StrCpy $INSTDIR "$INSTDIR" -1
dpre_notslash:
  ; 目录不存在或为空 → 直接用，不追加
  FindFirst $R0 $R1 "$INSTDIR\*.*"
  StrCpy $R2 "empty"
dpre_loop:
    StrCmp $R1 "" dpre_loop_end
    StrCmp $R1 "." dpre_next
    StrCmp $R1 ".." dpre_next
    StrCpy $R2 "notEmpty"
    Goto dpre_loop_end
dpre_next:
    FindNext $R0 $R1
    Goto dpre_loop
dpre_loop_end:
  FindClose $R0
  StrCmp $R2 "notEmpty" dpre_append dpre_pop
dpre_append:
  ; 路径已经以 TonyDash_StudyOS 结尾 → 不再追加（防 TonyDash_StudyOS\TonyDash_StudyOS）
  StrCpy $R1 "$INSTDIR" "" -16
  StrCmp $R1 "TonyDash_StudyOS" dpre_pop
  StrCpy $INSTDIR "$INSTDIR\TonyDash_StudyOS"
dpre_pop:
  Pop $R2
  Pop $R1
  Pop $R0
dpre_done:
FunctionEnd

Section "TonyDash学习终端（必需）" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"
  ; 覆盖安装：先清理旧版本的可执行文件与 _internal，
  ; 否则 File /r 只会覆盖同名文件，旧版 exe 会一直留在目录里。
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\TonyDash学习终端-Beta1.0.exe"
  Delete "$INSTDIR\TonyDash学习终端-Beta1.1.exe"
  Delete "$INSTDIR\TonyDash学习终端-Beta1.2.exe"
  Delete "$INSTDIR\TonyDash学习终端-Beta1.3.exe"
  Delete "$INSTDIR\TonyDash学习终端-Beta1.4.exe"
  File /r /x debug.log "${APP_SRC}\*.*"
  File /oname=用户协议.txt "EULA.txt"
  File /oname=README.md "${APP_README}"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  ; 开始菜单里的快捷方式总是创建（卸载入口也在里面）。
  ; 桌面快捷方式与开机自启由组件页上的两个可选 Section 决定，
  ; 放在这里无条件做会让那两个勾选框变成摆设。
  CreateDirectory "$SMPROGRAMS\TonyDash学习终端"
  CreateShortCut "$SMPROGRAMS\TonyDash学习终端\TonyDash学习终端.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortCut "$SMPROGRAMS\TonyDash学习终端\卸载 TonyDash学习终端.lnk" "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU64 "${OLD_KEY}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU64 "${UNINST_KEY}" "DisplayName" "${APP_NAME} ${APP_VERSION}"
  WriteRegStr HKCU64 "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU64 "${UNINST_KEY}" "Publisher" "xiaoyan2007"
  WriteRegStr HKCU64 "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU64 "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU64 "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU64 "${UNINST_KEY}" "NoRepair" 1
SectionEnd

Section "创建桌面快捷方式" SecDesktop
  CreateShortCut "$DESKTOP\TonyDash学习终端.lnk" "$INSTDIR\${APP_EXE}"
  DetailPrint "已在桌面创建 TonyDash学习终端 快捷方式。"
SectionEnd

; 开机自动启动默认**不勾**：替用户决定开机就跑，既拖慢开机也让人不安。
;
; 实现方式：往「启动」文件夹里放一个快捷方式（$SMPROGRAMS\Startup 就是
; 当前用户的启动文件夹）。
; 为什么不用注册表 Run 键 —— 实测联想电脑管家会把刚写进 Run 键的条目
; 挪到 Run\LenovoDisabled 并加上 rem| 前缀（＝禁用），开机根本不会启动，
; 而界面上开关还是开着的。启动文件夹里的快捷方式不会被它动。
; 与软件内设置页的「开机自动启动」开关用的是同一个文件，两边状态一致。
;
; /o = 可选项且默认不勾选。
Section /o "开机自动启动" SecStartup
  CreateShortCut "$SMPROGRAMS\Startup\TonyDash学习终端.lnk" "$INSTDIR\${APP_EXE}"
  DetailPrint "已设置开机自动启动（当前用户）。"
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "安装 TonyDash学习终端及运行所需组件（约 46 MB）。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "在桌面创建 TonyDash学习终端快捷方式。（默认勾选）"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecStartup} "登录 Windows 时自动启动 TonyDash学习终端。（默认不勾选，可稍后在软件设置里开启）"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Function .onInstSuccess
  ; 升级安装时用户可能取消勾选 ⇒ 旧版本留下的痕迹要清掉，
  ; 否则「界面说不装、桌面上却有」这种不一致最让人困惑。
  ; 静默安装（/S）也要处理，所以这里不能用 IfSilent 跳过。
  ${IfNot} ${SectionIsSelected} ${SecDesktop}
    Delete "$DESKTOP\TonyDash学习终端.lnk"
  ${EndIf}
  ${IfNot} ${SectionIsSelected} ${SecStartup}
    Delete "$SMPROGRAMS\Startup\TonyDash学习终端.lnk"
    ; 旧版本用的是注册表 Run 键，顺手清掉，免得留下一个指向旧目录的启动项。
    DeleteRegValue HKCU64 "Software\Microsoft\Windows\CurrentVersion\Run" "TonyDash学习终端"
  ${EndIf}
FunctionEnd

Section "Uninstall"
  Delete "$DESKTOP\TonyDash学习终端.lnk"
  Delete "$SMPROGRAMS\TonyDash学习终端\TonyDash学习终端.lnk"
  Delete "$SMPROGRAMS\TonyDash学习终端\卸载 TonyDash学习终端.lnk"
  RMDir "$SMPROGRAMS\TonyDash学习终端"
  ; 卸载必须把开机自启项一起清掉，否则会留下一个指向已删文件的启动项
  Delete "$SMPROGRAMS\Startup\TonyDash学习终端.lnk"
  DeleteRegValue HKCU64 "Software\Microsoft\Windows\CurrentVersion\Run" "TonyDash学习终端"
  DeleteRegKey HKCU64 "${UNINST_KEY}"
  DeleteRegKey HKCU64 "${OLD_KEY}"
  RMDir /r "$INSTDIR"
SectionEnd
