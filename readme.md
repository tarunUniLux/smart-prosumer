# ⚡ Smart Energy Trading in a Neighborhood

An interactive web-based simulation that explores how households can cooperate to trade electricity, use batteries efficiently, and reduce overall energy costs.

---

## 📌 Project Overview

This project models a neighborhood where households consume electricity, generate solar power, and store energy in batteries. Instead of relying only on the main power grid, homes can trade energy locally with their neighbors.

The system analyzes energy usage and market prices to determine the most cost-effective way to:

- Use locally generated solar power  
- Store energy in batteries  
- Trade energy with neighbors  
- Buy and sell electricity from the grid  

The goal is to minimize total costs while improving energy efficiency and sustainability.

---

## 🌍 Motivation

With the increasing adoption of renewable energy and home storage systems, electricity networks are becoming more decentralized. Local energy sharing can:

- Reduce dependency on centralized grids  
- Lower electricity costs  
- Improve grid stability  
- Support environmental sustainability  

This project demonstrates how such systems can work in practice through simulation and optimization.

---

## 🧩 Application Features

### 📊 Interactive Dashboard
The application runs in a web browser and allows users to interact with the simulation in real time.

### 🏘️ Neighborhood Modeling
Multiple households are modeled, each with:

- Electricity consumption  
- Solar generation  
- Battery storage  

### ⚡ Energy Trading System
Households can:

- Trade energy locally  
- Buy from the grid  
- Sell excess energy  

### 🔋 Battery Management
Each home can store and release energy based on efficiency and capacity.

### 📈 Optimization Engine
An optimization algorithm determines the most cost-effective energy strategy for the neighborhood.

### 📥 Data Export
Simulation results can be downloaded for further analysis.

---

## 🖥️ User Interface Structure

The application is organized into several sections:

1. **Meet the Neighborhood**  
   Displays aggregated energy consumption and production.

2. **Energy Market**  
   Shows electricity prices and allows fixed-price simulation.

3. **Simulation Horizon**  
   Lets users select how long the simulation runs.

4. **Household Behavior**  
   Configures battery and trading parameters.

5. **Run the Experiment**  
   Executes the optimization.

6. **Results and Visualization**  
   Displays savings, rankings, maps, and household stories.

---


## 📁 Files

- app_streamlit.py : Main Streamlit app
- simulation_trading_15min.py : Optimization engine
- houses_data/ : Household consumption data
- lux_prices_merged.csv : Market price data
- requirements.txt : Python dependencies

## How to Run

1. Install Python 3.9+
2. Install dependencies:

   pip install -r requirements.txt

3. Run the app:

   streamlit run app_streamlit.py
