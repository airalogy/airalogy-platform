import type { ConfigProviderProps } from "naive-ui"

export const themeOverrides: ConfigProviderProps["themeOverrides"] = {
  common: {
    fontFamily: "var(--aira-font-sans)",
    fontFamilyMono: "var(--aira-font-mono)",
    primaryColor: "#1A79FF",
    primaryColorHover: "#4181FD",
    primaryColorPressed: "#1454D4",
  },
  // Cascader: {
  //   optionTextColorActive: "#007bffFF",
  //   optionCheckMarkColor: "#007bffFF",
  //   loadingColor: "#007bffFF",
  // },

  Button: {
    // Solid actions use a deeper blue for white labels. Links and tabs keep the brand color.
    textColorPrimary: "#FFFFFF",
    textColorHoverPrimary: "#FFFFFF",
    textColorFocusPrimary: "#FFFFFF",
    textColorPressedPrimary: "#FFFFFF",
    colorPrimary: "#1765D6",
    colorHoverPrimary: "#1258BF",
    colorFocusPrimary: "#1258BF",
    colorPressedPrimary: "#104999",
    colorDisabledPrimary: "#A0C0FE",
    textColorDisabledPrimary: "#FFFFFF",

    borderPrimary: "1px solid transparent",
    borderHoverPrimary: "1px solid transparent",
    borderFocusPrimary: "1px solid transparent",
    borderPressedPrimary: "1px solid transparent",
    borderDisabledPrimary: "1px solid transparent",

    /** Large */
    fontSizeLarge: "16px",
    heightLarge: "48px",
    borderRadiusLarge: "8px",
    paddingLarge: "14px",
    iconMarginLarge: "8px",

    /** Medium */
    fontSizeMedium: "14px",
    heightMedium: "40px",
    borderRadiusMedium: "8px",
    paddingMedium: "12px",
    iconMarginMedium: "6px",

    /** Small */
    fontSizeSmall: "12px",
  },
  Tabs: {
    tabFontWeightActive: 500,
    tabFontSizeMedium: "1.125rem",
    tabPaddingMediumLine: "1.125rem 0",
  },
  // Menu: {
  //   itemHeight: "60px",
  //   borderRadius: "12px",
  // },
  Tag: {
    borderRadius: "6px",
  },
  Popover: {
    borderRadius: "8px",
  },
  Dropdown: {
    borderRadius: "8px",
  },
  Input: {
    heightMedium: "3rem",
    fontSizeMedium: "1rem",
    borderRadius: "8px",
  },
  Select: {
    peers: {
      InternalSelection: {
        heightMedium: "3rem",
        fontSizeMedium: "1rem",
        borderRadius: "8px",
      },
      InternalSelectMenu: {
        borderRadius: "6px",
        height: "14rem",
      },
    },
  },
  Message: {
    borderRadius: "6px",
  },
  List: {
    borderRadius: "6px",
  },
  Dialog: {
    borderRadius: "20px",
    padding: "20px 24px 24px 24px",
    iconSize: "24px",
    contentMargin: "20px 0",
    iconMargin: "0 8px 0 0",
    closeSize: "24px",
    closeIconSize: "20px",
    fontSize: "16px",
  },
  Notification: {
    borderRadius: "8px",
  },
  Card: {
    borderRadius: "10px",
  },

  DataTable: {
    thColor: "#F3F5F9",
  },

  Form: {
    labelFontSizeTopLarge: "16px",
    feedbackPadding: "2px 0",
    feedbackHeightLarge: "22px",
  },

  Upload: {
    borderRadius: "6px",
  },

  Cascader: {
    menuBorderRadius: "0 0 12px 12px",
    peers: {
      InternalSelection: {
        heightMedium: "3rem",
        fontSizeMedium: "1rem",
        borderRadius: "8px",
      },
    },
  },
}

export const lightThemeOverrides: ConfigProviderProps["themeOverrides"] = {
  common: {
    textColorBase: "#333333",
    textColor1: "#333333",
    textColor2: "#333333",
    textColor3: "#666666",
  },
  Button: {
    colorPressed: "#FFFFFF",
    itemTextColorActive: "#1A79FF",
    textColorFocus: "#1A79FF",
    textColorHover: "#1A79FF",
    textColorPressed: "#1A79FF",
    borderFocus: "#4181FD",

    /** Secondary */
    colorSecondary: "#1A79FF",
    colorSecondaryHover: "#F1F6FF",
    colorSecondaryPressed: "#DBE7FF",

    /** Tertiary */

    /** Quaternary */
    textColorQuaternary: "#1A79FF",
    textColorQuaternaryHover: "#4181FD",
    textColorQuaternaryPressed: "#1454D4",
    textColorQuaternaryFocus: "#1A79FF",

    /** Ghost */
    textColorGhost: "#666666",
    textColorGhostHover: "#4181FD",
    textColorGhostPressed: "#1454D4",
    textColorGhostDisabled: "#BCBCBC",

    /** Text */
    textColorText: "#1A79FF",
    textColorTextHover: "#4181FD",
    textColorTextPressed: "#1454D4",
    textColorTextDisabled: "#BCBCBC",

    /** Disabled */
    // colorDisabled: "#A0C0FE",
    borderDisabled: "#E5E6EB",
  },
  Tabs: {
    tabTextColorActiveBar: "#333333",
    tabTextColorActiveLine: "#333333",
    tabTextColorHoverBar: "#666666",
    tabTextColorHoverLine: "#666666",
  },
  Pagination: {
    itemTextColorHover: "#1A79FF",
    itemColorActive: "#1A79FF",
    itemTextColorActive: "#FFFFFF",
    itemColorActiveHover: "#1A79FF",
  },
  Input: {
    color: "#F7F8F9",
    colorFocus: "#FFFFFF",
  },
  Modal: {
    peers: { Card: { borderRadius: "20px", actionColor: "#FFFFFF" } },
  },
  Select: {
    peers: {
      InternalSelection: {
        color: "#F7F8F9",
      },
    },
  },
  Form: {
    labelTextColor: "#333333",
  },
  Steps: {
    indicatorTextColorProcess: "#333333",
  },
  Upload: {
    draggerBorder: "1px dashed #EAECF0",
    draggerBorderHover: "1px solid #EAECF0",
  },
  Timeline: {
    lineColor: "rgba(26, 121, 255, 0.6)",
  },
}

export const darkThemeOverrides: ConfigProviderProps["themeOverrides"] = {
  common: {
    textColorBase: "#FFFFFF",
    textColor1: "#FFFFFF",
    textColor2: "#FFFFFF",
    textColor3: "#FFFFFF",
  },
  Button: {
    colorPressed: "#FFFFFF",
    itemTextColorActive: "#1A79FF",
    textColorFocus: "#1A79FF",
    textColorHover: "#1A79FF",
    textColorPressed: "#1A79FF",
  },
  Upload: {
    draggerBorder: "1px dashed #EAECF0",
    draggerBorderHover: "1px solid #EAECF0",
  },
  Tabs: {
    tabTextColorBar: "#FFFFFF66",
    tabTextColorHoverBar: "#FFFFFF88",
    tabTextColorActiveBar: "#FFFFFF",
  },
  Tree: {
    nodeTextColor: "#FFFFFF",
    nodeColorHover: "#3C445399",
    nodeColorActive: "#3c4453",
  },
}
