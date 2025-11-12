# tracker/admin.py

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import (
    User, Food, FoodEntry, Exercise, ExerciseLog, 
    WeightLog, NutritionTip, WeeklySummary
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ['username', 'email', 'age', 'gender', 'current_weight', 'weight_goal', 'daily_calorie_goal']
    list_filter = ['gender', 'activity_level', 'weight_goal']
    search_fields = ['username', 'email']
    
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Health Information', {
            'fields': ('age', 'gender', 'height', 'current_weight')
        }),
        ('Goals', {
            'fields': ('activity_level', 'weight_goal', 'target_weight', 'weekly_goal')
        }),
        ('Daily Targets', {
            'fields': ('daily_calorie_goal', 'daily_protein_goal', 'daily_carbs_goal', 'daily_fat_goal')
        }),
    )


@admin.register(Food)
class FoodAdmin(admin.ModelAdmin):
    list_display = ['name', 'brand', 'category', 'calories', 'protein', 'carbohydrates', 'fat', 'is_verified', 'is_common']
    list_filter = ['is_verified', 'is_common', 'category', 'created_at']
    search_fields = ['name', 'brand', 'barcode']
    list_editable = ['is_verified', 'is_common']
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'brand', 'category', 'serving_size', 'serving_size_grams')
        }),
        ('Macronutrients', {
            'fields': ('calories', 'protein', 'carbohydrates', 'fat', 'fiber', 'sugar')
        }),
        ('Micronutrients', {
            'fields': ('sodium', 'cholesterol', 'vitamin_a', 'vitamin_c', 'calcium', 'iron'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('barcode', 'is_verified', 'is_common', 'created_by', 'created_at', 'updated_at')
        }),
    )


@admin.register(FoodEntry)
class FoodEntryAdmin(admin.ModelAdmin):
    list_display = ['user', 'food', 'servings', 'meal_type', 'consumed_at', 'total_calories']
    list_filter = ['meal_type', 'consumed_at']
    search_fields = ['user__username', 'food__name']
    date_hierarchy = 'consumed_at'
    readonly_fields = ['created_at', 'updated_at', 'total_calories', 'nutrition_display']
    autocomplete_fields = ['food']
    
    fieldsets = (
        ('Entry Information', {
            'fields': ('user', 'food', 'servings', 'meal_type', 'consumed_at')
        }),
        ('Calculated Nutrition', {
            'fields': ('total_calories', 'nutrition_display'),
            'classes': ('collapse',)
        }),
        ('Additional Info', {
            'fields': ('notes', 'created_at', 'updated_at')
        }),
    )
    
    def total_calories(self, obj):
        return f"{obj.total_calories():.1f} cal"
    total_calories.short_description = 'Total Calories'
    
    def nutrition_display(self, obj):
        nutrition = obj.nutritional_breakdown()
        return (
            f"Protein: {nutrition['protein']}g | "
            f"Carbs: {nutrition['carbohydrates']}g | "
            f"Fat: {nutrition['fat']}g | "
            f"Fiber: {nutrition['fiber']}g"
        )
    nutrition_display.short_description = 'Nutritional Breakdown'


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'intensity', 'met_value']
    list_filter = ['category', 'intensity']
    search_fields = ['name', 'category', 'description']
    
    fieldsets = (
        ('Exercise Information', {
            'fields': ('name', 'category', 'intensity')
        }),
        ('Calorie Calculation', {
            'fields': ('met_value', 'description')
        }),
    )


@admin.register(ExerciseLog)
class ExerciseLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'exercise', 'duration', 'calories_burned', 'performed_at']
    list_filter = ['performed_at', 'exercise__category', 'exercise__intensity']
    search_fields = ['user__username', 'exercise__name']
    date_hierarchy = 'performed_at'
    readonly_fields = ['created_at', 'calories_burned']
    autocomplete_fields = ['exercise']
    
    fieldsets = (
        ('Log Information', {
            'fields': ('user', 'exercise', 'duration', 'performed_at')
        }),
        ('Calculated Values', {
            'fields': ('calories_burned',)
        }),
        ('Additional Info', {
            'fields': ('notes', 'created_at')
        }),
    )


@admin.register(WeightLog)
class WeightLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'weight', 'recorded_at', 'created_at']
    list_filter = ['recorded_at']
    search_fields = ['user__username']
    date_hierarchy = 'recorded_at'
    readonly_fields = ['created_at']
    
    fieldsets = (
        ('Weight Entry', {
            'fields': ('user', 'weight', 'recorded_at')
        }),
        ('Additional Info', {
            'fields': ('notes', 'created_at')
        }),
    )


@admin.register(NutritionTip)
class NutritionTipAdmin(admin.ModelAdmin):
    list_display = ['title', 'category', 'priority', 'is_active', 'created_at']
    list_filter = ['category', 'is_active', 'created_at']
    search_fields = ['title', 'content']
    list_editable = ['priority', 'is_active']
    filter_horizontal = ['food_items']
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = (
        ('Tip Content', {
            'fields': ('title', 'content', 'category')
        }),
        ('Related Foods', {
            'fields': ('food_items',),
            'classes': ('collapse',)
        }),
        ('Display Settings', {
            'fields': ('is_active', 'priority')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(WeeklySummary)
class WeeklySummaryAdmin(admin.ModelAdmin):
    list_display = ['user', 'week_start', 'week_end', 'total_calories_consumed', 
                    'total_calories_burned', 'net_calories', 'weight_change', 'days_logged']
    list_filter = ['week_start']
    search_fields = ['user__username']
    date_hierarchy = 'week_start'
    readonly_fields = ['created_at']
    
    fieldsets = (
        ('Week Period', {
            'fields': ('user', 'week_start', 'week_end')
        }),
        ('Calorie Summary', {
            'fields': ('total_calories_consumed', 'total_calories_burned', 
                      'net_calories', 'average_daily_calories')
        }),
        ('Weight Tracking', {
            'fields': ('starting_weight', 'ending_weight', 'weight_change')
        }),
        ('Activity', {
            'fields': ('total_exercise_minutes', 'days_logged')
        }),
        ('Metadata', {
            'fields': ('created_at',)
        }),
    )