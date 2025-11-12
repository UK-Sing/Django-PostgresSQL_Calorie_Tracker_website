from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    UserViewSet, FoodViewSet, FoodEntryViewSet,
    ExerciseViewSet, ExerciseLogViewSet, WeightLogViewSet,
    NutritionTipViewSet, DashboardViewSet,
    # Gemini AI endpoints
    analyze_food_with_ai, analyze_and_save_food, quick_log_with_ai,
    batch_analyze_foods, get_ingredient_alternatives, analyze_meal_photo
)

router = DefaultRouter()
router.register(r'users', UserViewSet, basename='user')
router.register(r'foods', FoodViewSet, basename='food')
router.register(r'food-entries', FoodEntryViewSet, basename='foodentry')
router.register(r'exercises', ExerciseViewSet, basename='exercise')
router.register(r'exercise-logs', ExerciseLogViewSet, basename='exerciselog')
router.register(r'weight-logs', WeightLogViewSet, basename='weightlog')
router.register(r'nutrition-tips', NutritionTipViewSet, basename='nutritiontip')
router.register(r'dashboard', DashboardViewSet, basename='dashboard')

# Gemini AI endpoints
ai_patterns = [
    path('analyze-food/', analyze_food_with_ai, name='analyze-food'),
    path('analyze-and-save-food/', analyze_and_save_food, name='analyze-and-save-food'),
    path('quick-log/', quick_log_with_ai, name='quick-log'),
    path('batch-analyze/', batch_analyze_foods, name='batch-analyze'),
    path('ingredient-alternatives/', get_ingredient_alternatives, name='ingredient-alternatives'),
    path('analyze-photo/', analyze_meal_photo, name='analyze-photo'),
]

urlpatterns = [
    path('', include(router.urls)),
    path('ai/', include(ai_patterns)),
]