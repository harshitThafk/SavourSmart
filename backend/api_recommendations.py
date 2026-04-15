from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user
from recommendation import (
    build_collaborative_filtering_model,
    get_content_based_recommendations,
    get_time_based_suggestions,
    cross_recommendations,
    detect_order_anomalies,
)

import logging

recommendations_bp = Blueprint('recommendations', __name__, url_prefix='/api/recommendations')

@recommendations_bp.route('/collaborative', methods=['GET'])
@login_required
def collaborative_recommendations():
    from app import MenuItem
    algo = build_collaborative_filtering_model()
    if not algo:
        return jsonify({"message": "No recommendation data available"}), 404
    recs = cross_recommendations(current_user.id, algo, top_n=5)
    return jsonify([item.to_dict() for item in recs])

@recommendations_bp.route('/content', methods=['GET'])
@login_required
def content_recommendations():
    from app import MenuItem
    recs = get_content_based_recommendations(current_user.id, top_n=5)
    return jsonify([item.to_dict() for item in recs])

@recommendations_bp.route('/time-based', methods=['GET'])
def time_based_recommendations():
    recs = get_time_based_suggestions()
    return jsonify([item.to_dict() for item in recs])

@recommendations_bp.route('/anomalies', methods=['GET'])
@login_required
def order_anomalies():
    anomalies = detect_order_anomalies()
    return jsonify({"anomalous_order_ids": anomalies})

@recommendations_bp.route('/nutrition', methods=['GET'])
@login_required
def nutrition_recommendations():
    from app import MenuItem, User

    # Reload user from DB to get fresh nutrition goals
    user = User.query.get(current_user.id)
    calorie_goal = user.calorie_goal
    protein_goal = user.protein_goal
    carb_goal = user.carb_goal
    fat_goal = user.fat_goal

    logging.info(f"Nutrition goals for user {user.id}: calories={calorie_goal}, protein={protein_goal}, carbs={carb_goal}, fat={fat_goal}")

    if not all([calorie_goal, protein_goal, carb_goal, fat_goal]):
        missing_goals = []
        if not calorie_goal: missing_goals.append("calories")
        if not protein_goal: missing_goals.append("protein")
        if not carb_goal: missing_goals.append("carbs")
        if not fat_goal: missing_goals.append("fat")
        
        error_msg = f"Please set your nutrition goals in your profile first. Missing: {', '.join(missing_goals)}"
        logging.warning(f"User {user.id} has incomplete nutrition goals: {error_msg}")
        return jsonify({"error": error_msg}), 400

    items = MenuItem.query.all()
    logging.info(f"Total menu items: {len(items)}")

    # Get user allergies
    user_allergies = user.allergies or ""
    allergies_list = [allergy.strip().lower() for allergy in user_allergies.split(',') if allergy.strip()]

    # More flexible meal limits (40% of daily goals instead of 33%)
    meal_calorie_limit = calorie_goal / 2.5  # Allow larger portions
    meal_protein_limit = protein_goal / 2.5
    meal_carb_limit = carb_goal / 2.5
    meal_fat_limit = fat_goal / 2.5

    suitable_items = []
    filtered_by_allergy = 0
    
    for item in items:
        # Check allergies first
        item_ingredients = item.ingredients.lower() if item.ingredients else ""
        has_allergy = any(allergy in item_ingredients for allergy in allergies_list)
        
        if has_allergy:
            filtered_by_allergy += 1
            continue
        
        # More flexible nutrition filtering - only require calories to be reasonable
        if item.calories <= meal_calorie_limit * 1.2:  # Allow 20% over limit
            
            # Calculate how well it fits the goals (lower score = better fit)
            calorie_score = abs(item.calories - meal_calorie_limit * 0.8) / meal_calorie_limit
            protein_score = abs(item.protein - meal_protein_limit * 0.9) / meal_protein_limit if meal_protein_limit > 0 else 0
            carb_score = abs(item.carbs - meal_carb_limit * 0.7) / meal_carb_limit if meal_carb_limit > 0 else 0
            fat_score = abs(item.fat - meal_fat_limit * 0.6) / meal_fat_limit if meal_fat_limit > 0 else 0
            
            fit_score = calorie_score + protein_score + carb_score + fat_score
            
            item_dict = item.to_dict()
            item_dict['fit_score'] = fit_score
            item_dict['calorie_percentage'] = (item.calories / meal_calorie_limit) * 100
            item_dict['protein_percentage'] = (item.protein / meal_protein_limit) * 100 if meal_protein_limit > 0 else 0
            item_dict['carb_percentage'] = (item.carbs / meal_carb_limit) * 100 if meal_carb_limit > 0 else 0
            item_dict['fat_percentage'] = (item.fat / meal_fat_limit) * 100 if meal_fat_limit > 0 else 0
            item_dict['has_allergy'] = False
            
            suitable_items.append(item_dict)

    # Sort by fit score (best fit first)
    suitable_items.sort(key=lambda x: x['fit_score'])

    logging.info(f"Suitable items count: {len(suitable_items)}")

    recs = suitable_items[:5]
    logging.info(f"Returning {len(recs)} nutrition recommendations")
    
    # Return in the format expected by frontend
    return jsonify({
        "recommendations": recs,
        "meal_limits": {
            "calories": meal_calorie_limit,
            "protein": meal_protein_limit,
            "carbs": meal_carb_limit,
            "fat": meal_fat_limit
        },
        "daily_goals": {
            "calories": calorie_goal,
            "protein": protein_goal,
            "carbs": carb_goal,
            "fat": fat_goal
        },
        "stats": {
            "total_items": len(items),
            "filtered_by_allergy": filtered_by_allergy,
            "suitable_items": len(suitable_items)
        }
    })
