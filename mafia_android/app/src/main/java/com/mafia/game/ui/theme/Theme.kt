package com.mafia.game.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val Background = Color(0xFF0D0D12)
val SurfaceDeep = Color(0xFF16161E)
val SurfaceCard = Color(0xFF1E1E28)
val Crimson = Color(0xFFE53935)
val CrimsonDim = Color(0xFFB71C1C)
val Gold = Color(0xFFD4A24C)
val SlateText = Color(0xFFC9CED6)
val MutedText = Color(0xFF8A8F9A)
val AliveGreen = Color(0xFF66BB6A)
val DeadGrey = Color(0xFF757575)

private val MafiaColors = darkColorScheme(
    primary = Crimson,
    onPrimary = Color.White,
    primaryContainer = CrimsonDim,
    secondary = Gold,
    onSecondary = Color(0xFF1A1206),
    background = Background,
    onBackground = SlateText,
    surface = SurfaceDeep,
    onSurface = SlateText,
    surfaceVariant = SurfaceCard,
    onSurfaceVariant = SlateText,
    error = Color(0xFFFF6B6B),
    outline = Color(0xFF33333F)
)

private val MafiaTypography = Typography(
    headlineMedium = TextStyle(
        fontFamily = FontFamily.Serif,
        fontWeight = FontWeight.Bold,
        fontSize = 30.sp,
        lineHeight = 36.sp
    ),
    headlineSmall = TextStyle(
        fontFamily = FontFamily.Serif,
        fontWeight = FontWeight.Bold,
        fontSize = 24.sp,
        lineHeight = 30.sp
    ),
    titleLarge = TextStyle(
        fontFamily = FontFamily.Serif,
        fontWeight = FontWeight.SemiBold,
        fontSize = 21.sp,
        lineHeight = 26.sp
    ),
    bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 22.sp),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp),
    labelLarge = TextStyle(fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
)

@Composable
fun MafiaTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = MafiaColors,
        typography = MafiaTypography,
        content = content
    )
}
