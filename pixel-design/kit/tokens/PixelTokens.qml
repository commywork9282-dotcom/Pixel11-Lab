pragma Singleton
import QtQuick

QtObject {
    property bool dark: true

    readonly property color background: dark ? "#0D0E12" : "#FAF8FE"
    readonly property color error: dark ? "#FA746F" : "#A83836"
    readonly property color errorContainer: dark ? "#871F21" : "#FA746F"
    readonly property color errorDim: dark ? "#C54D4A" : "#67040D"
    readonly property color inverseOnSurface: dark ? "#545559" : "#9D9CA2"
    readonly property color inversePrimary: dark ? "#525E81" : "#AFC0F4"
    readonly property color inverseSurface: dark ? "#FAF8FE" : "#0D0E12"
    readonly property color onBackground: dark ? "#E4E5F0" : "#30323B"
    readonly property color onError: dark ? "#490006" : "#FFF7F6"
    readonly property color onErrorContainer: dark ? "#FF9993" : "#6E0A12"
    readonly property color onPrimary: dark ? "#333F61" : "#F9F8FF"
    readonly property color onPrimaryContainer: dark ? "#DBE2FF" : "#2A3B66"
    readonly property color onPrimaryFixed: dark ? "#293556" : "#142650"
    readonly property color onPrimaryFixedVariant: dark ? "#465174" : "#334470"
    readonly property color onSecondary: dark ? "#3A4052" : "#F9F8FF"
    readonly property color onSecondaryContainer: dark ? "#B9BED5" : "#4B5164"
    readonly property color onSecondaryFixed: dark ? "#393F51" : "#393F51"
    readonly property color onSecondaryFixedVariant: dark ? "#555B6E" : "#555B6E"
    readonly property color onSurface: dark ? "#E4E5F0" : "#30323B"
    readonly property color onSurfaceVariant: dark ? "#A9AAB5" : "#5D5F68"
    readonly property color onTertiary: dark ? "#604B73" : "#FFF6FF"
    readonly property color onTertiaryContainer: dark ? "#57426A" : "#57426A"
    readonly property color onTertiaryFixed: dark ? "#433056" : "#433056"
    readonly property color onTertiaryFixedVariant: dark ? "#614C74" : "#614C74"
    readonly property color outline: dark ? "#73757F" : "#797A84"
    readonly property color outlineVariant: dark ? "#464850" : "#B0B1BC"
    readonly property color primary: dark ? "#BAC5EE" : "#4E5E8B"
    readonly property color primaryContainer: dark ? "#465174" : "#AFC0F4"
    readonly property color primaryDim: dark ? "#ACB8E0" : "#41527F"
    readonly property color primaryFixed: dark ? "#C7D3FD" : "#AFC0F4"
    readonly property color primaryFixedDim: dark ? "#BAC5EE" : "#A2B2E5"
    readonly property color scrim: dark ? "#000000" : "#000000"
    readonly property color secondary: dark ? "#C0C6DD" : "#595E72"
    readonly property color secondaryContainer: dark ? "#353B4D" : "#DDE2F9"
    readonly property color secondaryDim: dark ? "#B3B8CE" : "#4D5366"
    readonly property color secondaryFixed: dark ? "#DDE2F9" : "#DDE2F9"
    readonly property color secondaryFixedDim: dark ? "#CED4EB" : "#CED4EB"
    readonly property color shadow: dark ? "#000000" : "#000000"
    readonly property color surface: dark ? "#0D0E12" : "#FAF8FE"
    readonly property color surfaceBright: dark ? "#2A2C34" : "#FAF8FE"
    readonly property color surfaceContainer: dark ? "#181920" : "#EEEDF6"
    readonly property color surfaceContainerHigh: dark ? "#1E1F26" : "#E7E7F1"
    readonly property color surfaceContainerHighest: dark ? "#23252E" : "#E1E2ED"
    readonly property color surfaceContainerLow: dark ? "#121318" : "#F4F3FA"
    readonly property color surfaceContainerLowest: dark ? "#000000" : "#FFFFFF"
    readonly property color surfaceDim: dark ? "#0D0E12" : "#D9D9E4"
    readonly property color surfaceTint: dark ? "#BAC5EE" : "#4E5E8B"
    readonly property color surfaceVariant: dark ? "#23252E" : "#E1E2ED"
    readonly property color tertiary: dark ? "#F2DEFF" : "#6C567F"
    readonly property color tertiaryContainer: dark ? "#E8CDFD" : "#E8CDFD"
    readonly property color tertiaryDim: dark ? "#E8CDFD" : "#5F4A72"

    readonly property var displayLarge: ({ size: 57, lineHeight: 64, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 57.0} })
    readonly property var displayLargeEmphasized: ({ size: 57, lineHeight: 64, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 57.0} })
    readonly property var displayMedium: ({ size: 45, lineHeight: 52, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 45.0} })
    readonly property var displayMediumEmphasized: ({ size: 45, lineHeight: 52, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 45.0} })
    readonly property var displaySmall: ({ size: 36, lineHeight: 44, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 36.0} })
    readonly property var displaySmallEmphasized: ({ size: 36, lineHeight: 44, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 36.0} })
    readonly property var headlineLarge: ({ size: 32, lineHeight: 40, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 32.0} })
    readonly property var headlineLargeEmphasized: ({ size: 32, lineHeight: 40, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 32.0} })
    readonly property var headlineMedium: ({ size: 28, lineHeight: 36, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 28.0} })
    readonly property var headlineMediumEmphasized: ({ size: 28, lineHeight: 36, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 28.0} })
    readonly property var headlineSmall: ({ size: 24, lineHeight: 32, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 24.0} })
    readonly property var headlineSmallEmphasized: ({ size: 24, lineHeight: 32, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 24.0} })
    readonly property var titleLarge: ({ size: 22, lineHeight: 28, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 22.0} })
    readonly property var titleLargeEmphasized: ({ size: 22, lineHeight: 28, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 22.0} })
    readonly property var titleMedium: ({ size: 16, lineHeight: 24, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 16.0} })
    readonly property var titleMediumEmphasized: ({ size: 16, lineHeight: 24, spacing: 0, axes: {"wght": 600.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 16.0} })
    readonly property var titleSmall: ({ size: 14, lineHeight: 20, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 14.0} })
    readonly property var titleSmallEmphasized: ({ size: 14, lineHeight: 20, spacing: 0, axes: {"wght": 600.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 14.0} })
    readonly property var bodyLarge: ({ size: 16, lineHeight: 24, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 16.0} })
    readonly property var bodyLargeEmphasized: ({ size: 16, lineHeight: 24, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 16.0} })
    readonly property var bodyMedium: ({ size: 14, lineHeight: 20, spacing: 0, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 14.0} })
    readonly property var bodyMediumEmphasized: ({ size: 14, lineHeight: 20, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 14.0} })
    readonly property var bodySmall: ({ size: 12, lineHeight: 16, spacing: 0.00833333, axes: {"wght": 400.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 12.0} })
    readonly property var bodySmallEmphasized: ({ size: 12, lineHeight: 16, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 12.0} })
    readonly property var labelLarge: ({ size: 14, lineHeight: 20, spacing: 0, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 14.0} })
    readonly property var labelLargeEmphasized: ({ size: 14, lineHeight: 20, spacing: 0, axes: {"wght": 600.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 14.0} })
    readonly property var labelMedium: ({ size: 12, lineHeight: 16, spacing: 0.00833333, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 12.0} })
    readonly property var labelMediumEmphasized: ({ size: 12, lineHeight: 16, spacing: 0.00833333, axes: {"wght": 600.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 12.0} })
    readonly property var labelSmall: ({ size: 11, lineHeight: 16, spacing: 0.00909091, axes: {"wght": 500.0, "wdth": 100.0, "GRAD": 0.0, "opsz": 11.0} })
    readonly property var labelSmallEmphasized: ({ size: 11, lineHeight: 16, spacing: 0.00909091, axes: {"wght": 600.0, "wdth": 100.0, "GRAD": 0.0, "ROND": 100.0, "opsz": 11.0} })

    readonly property int cornerLarge: 16
    readonly property int cornerMedium: 12
    readonly property int cornerSmall: 8
    readonly property int cornerXlarge: 28
    readonly property int cornerXsmall: 4

    readonly property var standardFastSpatial: ({ stiffness: 1400, damping: 0.9 })
    readonly property var standardFastEffect: ({ stiffness: 3800, damping: 1 })
    readonly property var standardDefaultSpatial: ({ stiffness: 700, damping: 0.9 })
    readonly property var standardDefaultEffect: ({ stiffness: 1600, damping: 1 })
    readonly property var standardSlowSpatial: ({ stiffness: 300, damping: 0.9 })
    readonly property var standardSlowEffect: ({ stiffness: 800, damping: 1 })
    readonly property var expressiveFastSpatial: ({ stiffness: 800, damping: 0.6 })
    readonly property var expressiveFastEffect: ({ stiffness: 3800, damping: 1 })
    readonly property var expressiveDefaultSpatial: ({ stiffness: 380, damping: 0.8 })
    readonly property var expressiveDefaultEffect: ({ stiffness: 1600, damping: 1 })
    readonly property var expressiveSlowSpatial: ({ stiffness: 200, damping: 0.8 })
    readonly property var expressiveSlowEffect: ({ stiffness: 800, damping: 1 })

    readonly property int durationExtraLong1: 700
    readonly property int durationExtraLong2: 800
    readonly property int durationExtraLong3: 900
    readonly property int durationExtraLong4: 1000
    readonly property int durationLong1: 450
    readonly property int durationLong2: 500
    readonly property int durationLong3: 550
    readonly property int durationLong4: 600
    readonly property int durationMedium1: 250
    readonly property int durationMedium2: 300
    readonly property int durationMedium3: 350
    readonly property int durationMedium4: 400
    readonly property int durationShort1: 50
    readonly property int durationShort2: 100
    readonly property int durationShort3: 150
    readonly property int durationShort4: 200

    readonly property var easingStandard: [0.2, 0.0, 0.0, 1.0, 1, 1]
    readonly property var easingStandardAccelerate: [0.3, 0.0, 1.0, 1.0, 1, 1]
    readonly property var easingStandardDecelerate: [0.0, 0.0, 0.0, 1.0, 1, 1]
    readonly property var easingEmphasized: [0.05, 0.0, 0.133333, 0.06, 0.166666, 0.4, 0.208333, 0.82, 0.25, 1.0, 1.0, 1.0]
    readonly property var easingEmphasizedAccelerate: [0.3, 0.0, 0.8, 0.15, 1, 1]
    readonly property var easingEmphasizedDecelerate: [0.05, 0.7, 0.1, 1.0, 1, 1]
    readonly property var easingFastOutSlowIn: [0.4, 0.0, 0.2, 1.0, 1, 1]
    readonly property var easingLinearOutSlowIn: [0.0, 0.0, 0.2, 1.0, 1, 1]
    readonly property var easingFastOutLinearIn: [0.4, 0.0, 1.0, 1.0, 1, 1]
    readonly property var easingFastOutExtraSlowIn: [0.05, 0.0, 0.133333, 0.06, 0.166666, 0.4, 0.208333, 0.82, 0.25, 1.0, 1.0, 1.0]
    readonly property var easingLauncherAppOpenX: [0.1217, 0.0462, 0.15, 0.4686, 0.1667, 0.66, 0.1834, 0.8878, 0.1667, 1.0, 1.0, 1.0]
    readonly property var easingLauncherEmphasizedInterpolator: [0.05, 0.0, 0.133333, 0.06, 0.166666, 0.4, 0.208333, 0.82, 0.25, 1.0, 1.0, 1.0]
    readonly property var easingLauncherDiscoBounce: [0.35, 0.0, 0.5, 1.0, 1, 1]
    readonly property var easingLauncherStandardDecelerate: [0.0, 0.0, 0.0, 1.0, 1, 1]
}
