package FuelSystem {
	view view1 : StandardViewDefinitions::GeneralView {
		expose FuelSystemDef::FuelSystem::'Energy converter';
		expose FuelSystemDef::FuelSystem::'Energy converter backup';
		expose FuelSystemDef::FuelSystem::FuelInjector;
		expose FuelSystemDef::FuelSystem::FuelPump;
		expose FuelSystemDef::FuelSystem::FuelTank;
		expose FuelSystemDef::FuelSystem::'Drive System';
		expose FuelSystemDef;
		expose FuelSystemDef::DriveSystemType;
		expose FuelSystemDef::EnergyConverterType;
		expose FuelSystemDef::Fuel;
		expose FuelSystemDef::Electricity;
		expose FuelSystemDef::FuelPumpType;
		expose FuelSystemDef::FuelTankType;
		expose FuelSystemDef::FuelSystem;
		expose FuelSystemDef::FuelInjectorType;
	}
	view 'interconnection view' : StandardViewDefinitions::InterconnectionView {
		expose FuelSystemDef::EnergyConverterType;
		expose FuelSystemDef::FuelSystem;
		expose FuelSystemDef::FuelSystem::'Drive System';
		expose FuelSystemDef::FuelSystem::FuelInjector;
		expose FuelSystemDef::FuelSystem::FuelPump;
		expose FuelSystemDef::FuelSystem::FuelTank;
		expose FuelSystemDef::FuelSystem::'Energy converter';
		expose FuelSystemDef::FuelSystem::'Energy converter backup';
		expose FuelSystemDef::FuelSystem::testA;
		expose FuelSystemDef::FuelSystem::testB;
		expose FuelSystemDef::FuelSystem::testB::port1Out;
		expose FuelSystemDef::FuelSystem::testA::port1In;
	}
	package FuelSystemDef {
		part def DriveSystemType {
			in port 'Receive fuel' : Fuel;
		}
		part def EnergyConverterType {
			out port 'Convert Energy' : Electricity;
		}
		item def Fuel;
		item def Electricity;
		part def FuelPumpType {
			in port 'Pump fuel in' : Fuel;
			in port 'Receive power' : Electricity;
			out port 'Pump fuel out' : Fuel;
		}
		part def FuelTankType {
			out port 'Provide fuel' : Fuel;
		}
		part def FuelInjectorType {
            out port 'Inject Fuel' : Fuel;
            in port 'Receive power' : Electricity;
            in port 'Receive fuel' : Fuel;
        }
		part def FuelSystem {
			part 'Drive System' : DriveSystemType {
				in port :>> 'Receive fuel';
			}
			part FuelInjector : FuelInjectorType {
				in port :>> 'Receive power';
				in port :>> 'Receive fuel';
				out port :>> 'Inject Fuel';
			}
			part FuelPump : FuelPumpType {
				in port :>> 'Receive power';
				in port :>> 'Pump fuel in';
				out port :>> 'Pump fuel out';
			}
			part FuelTank : FuelTankType {
				out port :>> 'Provide fuel';
			}
			part 'Energy converter' : EnergyConverterType {
				out port :>> 'Convert Energy';
			}
			part 'Energy converter backup' : EnergyConverterType {
				out port :>> 'Convert Energy';
			}
			connection 'HP power line' connect FuelPump.'Pump fuel out' to FuelInjector.'Receive fuel';
			connection 'LP fuel line' connect FuelTank.'Provide fuel' to FuelPump.'Pump fuel in';
			connection 'Injection channel' connect FuelInjector.'Inject Fuel' to 'Drive System'.'Receive fuel';
			connection 'Wire1' connect 'Energy converter'.'Convert Energy' to FuelPump.'Receive power';
			connection 'Wire2' connect 'Energy converter backup'.'Convert Energy' to FuelInjector.'Receive power';
			connection 'Wire3' connect 'Energy converter'.'Convert Energy' to FuelInjector.'Receive power';
			connection 'Wire4' connect 'Energy converter backup'.'Convert Energy' to FuelPump.'Receive power';
		}
	}
}